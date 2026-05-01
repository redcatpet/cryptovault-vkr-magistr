"""Risk-profiling question bank.

Adapted from the testing methodology required of broker-dealers in the
Russian Federation by the Bank of Russia for unqualified investors
(Положение Банка России № 706-П, методические рекомендации к ст. 3.1
ФЗ № 39-ФЗ «О рынке ценных бумаг»). The original 7-question bank for
qualifying retail clients screens for: investment horizon, drawdown
tolerance, prior experience with volatile assets, investment goal, the
share of liquid savings being committed, age (as a proxy for proximity
to a payout horizon), and absolute loss tolerance.

We adapt those constructs to the cryptocurrency domain — replacing
"securities with margin trading" with "volatile crypto assets" and
adjusting drawdown thresholds (30% rather than 10%) to reflect the
higher historical volatility of the asset class.

Each question has a list of options. Each option carries a score in
the range 0–6 (higher = more risk-tolerant). The total across all
seven questions falls into the bands documented in
``risk_profiling.compute_profile``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class Option:
    """A single answer option."""
    text: str
    score: int


@dataclass(frozen=True)
class Question:
    """A single risk-profiling question."""
    id: str
    text: str
    rationale: str  # not shown to the user — kept for documentation / audit
    options: List[Option]


QUESTIONS: List[Question] = [
    Question(
        id="horizon",
        text="На какой срок вы планируете инвестировать в криптовалюты?",
        rationale=(
            "Investment horizon is the strongest single predictor of risk "
            "capacity in classical finance (Markowitz 1952, Brinson et al. "
            "1986). Longer horizons absorb short-term volatility."
        ),
        options=[
            Option("Менее 6 месяцев", 0),
            Option("6 месяцев — 1 год", 2),
            Option("1–3 года", 4),
            Option("Более 3 лет", 6),
        ],
    ),
    Question(
        id="drawdown_reaction",
        text=(
            "Стоимость вашего портфеля упала на 30% за месяц. "
            "Как вы поступите?"
        ),
        rationale=(
            "Models the 'panic selling' bias documented in behavioural "
            "finance (Kahneman & Tversky 1979). Required wording in the "
            "Bank of Russia unqualified-investor test, drawdown changed "
            "from 10% to 30% to reflect crypto volatility."
        ),
        options=[
            Option("Продам всё, чтобы избежать дальнейших потерь", 0),
            Option("Продам часть позиций, чтобы снизить риск", 1),
            Option("Не буду ничего менять, дождусь восстановления", 4),
            Option("Докуплю по сниженной цене", 6),
        ],
    ),
    Question(
        id="experience",
        text=(
            "Каков ваш опыт работы с волатильными активами "
            "(акции, ETF, криптовалюты, деривативы)?"
        ),
        rationale=(
            "Direct mapping of the Bank of Russia § 3.1 question on prior "
            "experience with margin / structured / non-listed instruments."
        ),
        options=[
            Option("Никакого опыта", 0),
            Option("Менее 1 года, только наблюдение", 1),
            Option("1–3 года активной работы", 3),
            Option("Более 3 лет, регулярная торговля", 5),
        ],
    ),
    Question(
        id="goal",
        text="Какова ваша основная цель инвестирования в криптовалюты?",
        rationale=(
            "Goal alignment is referenced both in the Bank of Russia test "
            "and in robo-advisor design (Wealthfront, Betterment). "
            "Speculative goals correlate with higher risk capacity."
        ),
        options=[
            Option("Сохранить покупательную способность сбережений", 0),
            Option("Получить доход чуть выше банковского депозита", 2),
            Option("Существенно приумножить капитал", 4),
            Option("Спекулятивный краткосрочный заработок", 5),
        ],
    ),
    Question(
        id="savings_share",
        text=(
            "Какую долю своих свободных накоплений вы готовы вложить "
            "в криптоактивы?"
        ),
        rationale=(
            "The Bank of Russia test mandates explicit measurement of the "
            "share of total savings exposed to risk. >50% in a volatile "
            "asset class is a structural red flag for retail clients."
        ),
        options=[
            Option("До 5%", 0),
            Option("5–15%", 2),
            Option("15–35%", 4),
            Option("Более 35%", 6),
        ],
    ),
    Question(
        id="age_window",
        text="К какому из периодов жизни вы себя относите?",
        rationale=(
            "Used as a proxy for proximity to a need for liquidity, NOT "
            "as raw age (which would be discriminatory and uninformative). "
            "Capacity-to-absorb-loss decreases as one approaches the "
            "payout horizon (retirement, education for children, etc.)."
        ),
        options=[
            Option("Накопление и активная карьера, 10+ лет до крупных трат", 5),
            Option("Стабильная работа, до 10 лет до крупных трат", 3),
            Option("Близко к крупным расходам (5 лет и менее)", 1),
            Option("Зависимость от текущего капитала / на пенсии", 0),
        ],
    ),
    Question(
        id="loss_tolerance",
        text=(
            "Какой максимальный убыток по криптопортфелю вы готовы "
            "перенести без эмоционального дискомфорта?"
        ),
        rationale=(
            "Direct measure of subjective loss tolerance. Maps to the "
            "'maximum acceptable loss' question in suitability "
            "questionnaires (FINRA 2090, MiFID II)."
        ),
        options=[
            Option("Любая потеря неприемлема", 0),
            Option("До 10% от вложенной суммы", 1),
            Option("До 25% от вложенной суммы", 3),
            Option("Готов(а) к потере 50% и более", 6),
        ],
    ),
]


def get_questions_for_api() -> list[dict]:
    """Serialise the question bank for the public REST API.

    We intentionally drop ``rationale`` and ``score`` from the response
    so the user can't reverse-engineer the scoring rubric; only ``id``,
    ``text`` and ordered option labels are exposed.
    """
    return [
        {
            "id": q.id,
            "text": q.text,
            "options": [{"text": o.text} for o in q.options],
        }
        for q in QUESTIONS
    ]


# Used by tests + service to look up scores by (question_id, option_index)
def score_for(question_id: str, option_index: int) -> int:
    for q in QUESTIONS:
        if q.id == question_id:
            if 0 <= option_index < len(q.options):
                return q.options[option_index].score
            raise ValueError(
                f"option_index {option_index} out of range for "
                f"question {question_id!r} ({len(q.options)} options)"
            )
    raise KeyError(f"unknown question id: {question_id!r}")
