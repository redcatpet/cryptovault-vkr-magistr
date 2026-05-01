"""Risk profile ORM model.

A user has at most one risk profile (uniqueness on user_id). Computed by
`services.risk_profiling.compute_profile` from the user's answers to a
fixed set of questions and persisted here so portfolio recommendations
can fetch it without re-asking.
"""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class RiskProfileType(str, enum.Enum):
    CONSERVATIVE = "CONSERVATIVE"
    MODERATE = "MODERATE"
    AGGRESSIVE = "AGGRESSIVE"


class RiskProfile(Base):
    __tablename__ = "risk_profiles"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_risk_profile_user"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    profile_type: Mapped[RiskProfileType] = mapped_column(
        Enum(RiskProfileType, name="risk_profile_type"),
        nullable=False,
    )
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    # Stored as JSON for portability across PG and SQLite. Keys are question
    # ids (e.g. "horizon"), values are the index of the chosen option (int).
    answers: Mapped[dict] = mapped_column(JSON, nullable=False)
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    user: Mapped["User"] = relationship(  # type: ignore[name-defined]
        "User",
        backref="risk_profile",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<RiskProfile user_id={self.user_id} "
            f"type={self.profile_type.value} score={self.score}>"
        )
