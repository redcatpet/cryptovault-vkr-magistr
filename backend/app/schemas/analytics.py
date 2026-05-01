"""Analytics schemas."""

from datetime import datetime

from pydantic import BaseModel


class AllocationSlice(BaseModel):
    coin_id: str
    symbol: str
    name: str
    market_value: float
    allocation_percent: float


class PerformancePoint(BaseModel):
    timestamp: datetime
    value: float


class AssetPerformance(BaseModel):
    coin_id: str
    symbol: str
    name: str
    volatility: float | None = None
    return_percent: float | None = None
    sharpe: float | None = None
    max_drawdown: float | None = None


class CorrelationCell(BaseModel):
    a: str
    b: str
    value: float


class PortfolioAnalytics(BaseModel):
    portfolio_id: int
    window_days: int
    total_value: float
    total_cost: float
    unrealized_pnl: float
    unrealized_pnl_percent: float
    allocations: list[AllocationSlice]
    per_asset: list[AssetPerformance]
    correlation: list[CorrelationCell]
    value_series: list[PerformancePoint]
