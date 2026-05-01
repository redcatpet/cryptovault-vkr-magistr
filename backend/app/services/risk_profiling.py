"""Risk-profiling service.

Translates the user's answers to the question bank in
``risk_profiling_questions`` into a numerical score, classifies the
score into one of three risk profiles, and persists the result.

Score bands (sum across all 7 questions, max possible = 38):
    0–13   → CONSERVATIVE
    14–27  → MODERATE
    28+    → AGGRESSIVE

The bands intentionally lean conservative (default to
CONSERVATIVE on ambiguous totals) — consistent with consumer-protection
oriented robo-advisor design and Bank of Russia recommendations on
testing of unqualified investors.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Mapping

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.risk_profile import RiskProfile, RiskProfileType
from app.models.user import User
from app.services.risk_profiling_questions import QUESTIONS, score_for


# ----------------------- Score bands -----------------------------------

CONSERVATIVE_MAX = 13   # 0..13   inclusive
MODERATE_MAX = 27       # 14..27  inclusive
# 28+ → AGGRESSIVE


@dataclass(frozen=True)
class RiskProfileResult:
    profile_type: RiskProfileType
    score: int
    max_score: int
    answered: int
    questions_total: int


def compute_profile(answers: Mapping[str, int]) -> RiskProfileResult:
    """Compute a risk-profile result from a user's answers.

    Parameters
    ----------
    answers : mapping question_id → chosen option index (0-based).

    Raises
    ------
    HTTPException 400
        If any required question is missing or any value is out of range.
    """
    required = {q.id for q in QUESTIONS}
    missing = required - set(answers.keys())
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Missing answers for questions: "
                + ", ".join(sorted(missing))
            ),
        )
    extras = set(answers.keys()) - required
    if extras:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unknown question ids: " + ", ".join(sorted(extras)),
        )

    score = 0
    for q in QUESTIONS:
        try:
            idx = int(answers[q.id])
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Answer for {q.id} must be an integer index",
            )
        try:
            score += score_for(q.id, idx)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    if score <= CONSERVATIVE_MAX:
        profile = RiskProfileType.CONSERVATIVE
    elif score <= MODERATE_MAX:
        profile = RiskProfileType.MODERATE
    else:
        profile = RiskProfileType.AGGRESSIVE

    max_score = sum(max(o.score for o in q.options) for q in QUESTIONS)

    return RiskProfileResult(
        profile_type=profile,
        score=score,
        max_score=max_score,
        answered=len(answers),
        questions_total=len(QUESTIONS),
    )


# ---------------------- Persistence helpers ----------------------------


async def save_or_update(
    db: AsyncSession,
    user: User,
    answers: Mapping[str, int],
) -> tuple[RiskProfile, RiskProfileResult]:
    """Compute, then upsert the user's profile."""
    result = compute_profile(answers)

    existing = await db.scalar(
        select(RiskProfile).where(RiskProfile.user_id == user.id)
    )
    now = datetime.now(timezone.utc)
    if existing is None:
        rp = RiskProfile(
            user_id=user.id,
            profile_type=result.profile_type,
            score=result.score,
            answers=dict(answers),
            completed_at=now,
        )
        db.add(rp)
    else:
        existing.profile_type = result.profile_type
        existing.score = result.score
        existing.answers = dict(answers)
        existing.completed_at = now
        rp = existing

    await db.commit()
    await db.refresh(rp)
    return rp, result


async def get_profile(db: AsyncSession, user: User) -> RiskProfile | None:
    return await db.scalar(
        select(RiskProfile).where(RiskProfile.user_id == user.id)
    )
