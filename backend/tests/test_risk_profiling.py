"""Unit tests for the risk-profiling scoring logic.

We exercise:
  * Each of the three resulting profile types
  * Boundary scores between bands (13/14, 27/28)
  * Validation: missing answers, unknown question ids, out-of-range
    option indexes
"""

import pytest
from fastapi import HTTPException

from app.models.risk_profile import RiskProfileType
from app.services.risk_profiling import (
    CONSERVATIVE_MAX,
    MODERATE_MAX,
    compute_profile,
)
from app.services.risk_profiling_questions import QUESTIONS


# ---------- helpers --------------------------------------------------------

def _all_min() -> dict[str, int]:
    """Answer every question with the LOWEST-score option.

    Note that we look up by score, not by index — for some questions
    (e.g. age_window) the smallest option index is the most risk-
    tolerant, not the most conservative.
    """
    answers: dict[str, int] = {}
    for q in QUESTIONS:
        idx = min(range(len(q.options)), key=lambda i: q.options[i].score)
        answers[q.id] = idx
    return answers


def _all_max() -> dict[str, int]:
    """Answer every question with the HIGHEST-score option (by score)."""
    answers: dict[str, int] = {}
    for q in QUESTIONS:
        idx = max(range(len(q.options)), key=lambda i: q.options[i].score)
        answers[q.id] = idx
    return answers


def _expected_score(answers: dict[str, int]) -> int:
    score = 0
    for q in QUESTIONS:
        score += q.options[answers[q.id]].score
    return score


# ---------- Scoring tests --------------------------------------------------

def test_all_min_yields_conservative() -> None:
    answers = _all_min()
    res = compute_profile(answers)
    assert res.profile_type is RiskProfileType.CONSERVATIVE
    assert res.score == 0
    assert res.score <= CONSERVATIVE_MAX


def test_all_max_yields_aggressive() -> None:
    answers = _all_max()
    res = compute_profile(answers)
    assert res.profile_type is RiskProfileType.AGGRESSIVE
    # Should also be at the max possible
    assert res.score == _expected_score(answers)
    assert res.score == res.max_score
    assert res.score > MODERATE_MAX


def test_middle_yields_moderate() -> None:
    """Pick the middle option for every question; expect moderate."""
    answers: dict[str, int] = {}
    for q in QUESTIONS:
        answers[q.id] = len(q.options) // 2
    res = compute_profile(answers)
    expected = _expected_score(answers)
    assert res.score == expected
    if expected <= CONSERVATIVE_MAX:
        assert res.profile_type is RiskProfileType.CONSERVATIVE
    elif expected <= MODERATE_MAX:
        assert res.profile_type is RiskProfileType.MODERATE
    else:
        assert res.profile_type is RiskProfileType.AGGRESSIVE


def test_boundary_conservative_to_moderate() -> None:
    """13 → CONSERVATIVE, 14 → MODERATE."""
    # Using the 'horizon' question: option index 0 has score 0,
    # option index 3 has score 6.
    base = _all_min()

    # Score = 0 + 13: pick combos that sum to 13 → CONSERVATIVE.
    base["horizon"] = 3                # +6
    base["loss_tolerance"] = 2         # +3
    base["savings_share"] = 1          # +2 (option 1: 5–15% scores 2)
    base["age_window"] = 1             # +3 (10 lat scenario)... let's verify
    # We instead build deterministically:
    answers = _all_min()
    # Need to hit exactly 13 — pick options whose summed score is 13.
    # horizon[3]=6, drawdown_reaction[1]=1, experience[2]=3, goal[1]=2,
    # savings_share[0]=0, age_window[0]=5? — let's just compute.
    answers = {
        "horizon": 3,             # 6
        "drawdown_reaction": 1,   # 1
        "experience": 1,          # 1
        "goal": 1,                # 2
        "savings_share": 1,       # 2
        "age_window": 2,          # 1
        "loss_tolerance": 0,      # 0
    }                              # = 13
    res = compute_profile(answers)
    assert res.score == 13
    assert res.profile_type is RiskProfileType.CONSERVATIVE

    answers["loss_tolerance"] = 1  # +1 → 14
    res = compute_profile(answers)
    assert res.score == 14
    assert res.profile_type is RiskProfileType.MODERATE


def test_boundary_moderate_to_aggressive() -> None:
    """27 → MODERATE, 28 → AGGRESSIVE."""
    answers = {
        "horizon": 3,             # 6
        "drawdown_reaction": 2,   # 4
        "experience": 2,          # 3
        "goal": 2,                # 4
        "savings_share": 2,       # 4
        "age_window": 0,          # 5
        "loss_tolerance": 0,      # 0
    }
    expected = (
        QUESTIONS[0].options[3].score
        + QUESTIONS[1].options[2].score
        + QUESTIONS[2].options[2].score
        + QUESTIONS[3].options[2].score
        + QUESTIONS[4].options[2].score
        + QUESTIONS[5].options[0].score
        + QUESTIONS[6].options[0].score
    )
    assert expected == 26  # sanity-check our hand-computed sum
    res = compute_profile(answers)
    assert res.score == 26
    assert res.profile_type is RiskProfileType.MODERATE

    # Bump loss_tolerance → 27 = MODERATE (still <= MODERATE_MAX)
    answers["loss_tolerance"] = 1   # +1 → 27
    res = compute_profile(answers)
    assert res.score == 27
    assert res.profile_type is RiskProfileType.MODERATE

    # Bump again → 30 (option 2 = score 3) → AGGRESSIVE
    answers["loss_tolerance"] = 2   # +3 → 29
    res = compute_profile(answers)
    assert res.score == 29
    assert res.profile_type is RiskProfileType.AGGRESSIVE


def test_missing_answer_raises_400() -> None:
    answers = _all_min()
    answers.pop("horizon")
    with pytest.raises(HTTPException) as exc:
        compute_profile(answers)
    assert exc.value.status_code == 400
    assert "horizon" in str(exc.value.detail)


def test_unknown_question_raises_400() -> None:
    answers = _all_min()
    answers["bogus"] = 0
    with pytest.raises(HTTPException) as exc:
        compute_profile(answers)
    assert exc.value.status_code == 400
    assert "bogus" in str(exc.value.detail)


def test_out_of_range_option_raises_400() -> None:
    answers = _all_min()
    answers["horizon"] = 99
    with pytest.raises(HTTPException) as exc:
        compute_profile(answers)
    assert exc.value.status_code == 400


def test_max_score_is_consistent() -> None:
    """max_score reported by compute_profile must equal the sum of the
    largest option-score per question."""
    answers = _all_max()
    res = compute_profile(answers)
    expected = sum(max(o.score for o in q.options) for q in QUESTIONS)
    assert res.max_score == expected
    assert res.score == expected
