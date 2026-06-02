"""Asset risk-group ORM model.

Each row is the latest risk classification for one MOEX security, refreshed
by the background scheduler. Used by the portfolio-recommendation service
to translate user holdings into a 3-bucket allocation by risk.

Risk grouping follows the model described in the thesis (gl. 1.3):

    σᵢ = std(rₜ) · √252            (annualised volatility, eq. 1.2)
    cut-offs: Q33, Q67 of σ over the analysable universe
    group(σᵢ) = low / mid / high

Fields:
    ticker                 MOEX SECID (e.g. 'SBER'), primary key
    risk_group             'low' | 'mid' | 'high'
    volatility_annualised  σ — std of daily log-returns × √252
    sample_size_days       trading days used in the σ estimate
    updated_at_run         when this row was last refreshed
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AssetRiskGroup(Base):
    __tablename__ = "asset_risk_groups"

    ticker: Mapped[str] = mapped_column(String(32), primary_key=True)
    risk_group: Mapped[str] = mapped_column(String(8), nullable=False, index=True)
    volatility_annualised: Mapped[float] = mapped_column(Float, nullable=False)
    sample_size_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at_run: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<AssetRiskGroup {self.ticker} group={self.risk_group!r}"
            f" σ={self.volatility_annualised:.3f}>"
        )
