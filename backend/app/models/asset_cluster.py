"""Asset clustering ORM model.

Each row is the latest cluster assignment for one cryptocurrency, refreshed
daily by the background scheduler. Used by the portfolio-recommendation
service to translate user holdings into a 4-bucket allocation vector.

Fields:
    coin_id           CoinGecko id, primary key
    cluster_id        integer 0..k-1 — the raw KMeans label
    cluster_label     human-readable bucket: stablecoins / blue_chip /
                      mid_cap / high_risk
    volatility_30d    standard deviation of daily log-returns over 30 days
    market_cap_log    log10(market_cap_in_usd)
    btc_correlation   Pearson correlation of daily returns with BTC over 90d
    updated_at        when this row was (re-)written by the scheduler
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AssetCluster(Base):
    __tablename__ = "asset_clusters"

    coin_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    cluster_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    cluster_label: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    volatility_30d: Mapped[float] = mapped_column(Float, nullable=False)
    market_cap_log: Mapped[float] = mapped_column(Float, nullable=False)
    btc_correlation: Mapped[float] = mapped_column(Float, nullable=False)
    updated_at_run: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<AssetCluster {self.coin_id} cluster={self.cluster_id}"
            f" label={self.cluster_label!r}>"
        )
