"""Analytics service: compute returns, volatility, correlation, Sharpe, drawdown.

The Sharpe we report uses risk-free rate = 0 (standard assumption for crypto
analytics). With a non-zero rf, the formula is (mean_ret - rf) / daily_vol.
"""

from __future__ import annotations

import asyncio
import math
from datetime import datetime, timezone
from typing import Iterable

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.integrations.coingecko import get_coingecko
from app.models.user import User
from app.schemas.analytics import (
    AllocationSlice,
    AssetPerformance,
    CorrelationCell,
    PerformancePoint,
    PortfolioAnalytics,
)
from app.services import portfolio_service

logger = get_logger(__name__)

TRADING_DAYS_PER_YEAR = 365  # crypto trades 24/7
RISK_FREE_RATE_DAILY = 0.0  # effectively zero for crypto portfolios


def _returns_from_prices(prices: list[float]) -> list[float]:
    out: list[float] = []
    for i in range(1, len(prices)):
        prev = prices[i - 1]
        if prev <= 0:
            continue
        out.append((prices[i] - prev) / prev)
    return out


def _std(values: Iterable[float]) -> float:
    vals = list(values)
    if len(vals) < 2:
        return 0.0
    mean = sum(vals) / len(vals)
    var = sum((v - mean) ** 2 for v in vals) / (len(vals) - 1)
    return math.sqrt(var)


def _mean(values: Iterable[float]) -> float:
    vals = list(values)
    if not vals:
        return 0.0
    return sum(vals) / len(vals)


def _pearson(a: list[float], b: list[float]) -> float:
    n = min(len(a), len(b))
    if n < 2:
        return 0.0
    a = a[-n:]
    b = b[-n:]
    ma = _mean(a)
    mb = _mean(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    den_a = math.sqrt(sum((x - ma) ** 2 for x in a))
    den_b = math.sqrt(sum((y - mb) ** 2 for y in b))
    if den_a == 0 or den_b == 0:
        return 0.0
    return num / (den_a * den_b)


def _max_drawdown(prices: list[float]) -> float:
    if len(prices) < 2:
        return 0.0
    peak = prices[0]
    max_dd = 0.0
    for p in prices:
        if p > peak:
            peak = p
        if peak > 0:
            dd = (peak - p) / peak
            if dd > max_dd:
                max_dd = dd
    return max_dd * 100  # percent


async def compute_analytics(
    db: AsyncSession, user: User, portfolio_id: int, window_days: int = 30
) -> PortfolioAnalytics:
    summary = await portfolio_service.build_summary(db, user, portfolio_id)
    holdings = summary.holdings
    cg = get_coingecko()
    currency = (user.display_currency or "usd").lower()

    # --- Allocation slices ---
    allocations = [
        AllocationSlice(
            coin_id=h.coin_id,
            symbol=h.symbol,
            name=h.name,
            market_value=h.market_value or 0.0,
            allocation_percent=h.allocation_percent or 0.0,
        )
        for h in holdings
        if (h.market_value or 0) > 0
    ]

    # --- Per-asset historical analytics + portfolio value series ---
    per_asset: list[AssetPerformance] = []
    price_series: dict[str, list[tuple[int, float]]] = {}

    active_holdings = [h for h in holdings if h.quantity > 0]

    async def _fetch(h):
        try:
            chart = await cg.get_market_chart(
                coin_id=h.coin_id, days=window_days, vs_currency=currency,
            )
        except Exception as exc:
            logger.debug("analytics.chart_fetch_failed", coin=h.coin_id, error=str(exc))
            chart = {"prices": []}
        return h, chart

    fetched = await asyncio.gather(*[_fetch(h) for h in active_holdings]) if active_holdings else []

    for h, chart in fetched:
        prices_raw: list[list[float]] = chart.get("prices") or []
        timed_prices = [(int(p[0]), float(p[1])) for p in prices_raw if p and len(p) >= 2]
        price_series[h.coin_id] = timed_prices

        prices_only = [p[1] for p in timed_prices]
        if len(prices_only) >= 2:
            returns = _returns_from_prices(prices_only)
            daily_vol = _std(returns)
            annualized_vol = daily_vol * math.sqrt(TRADING_DAYS_PER_YEAR) * 100
            total_ret = (prices_only[-1] - prices_only[0]) / prices_only[0] * 100
            mean_ret = _mean(returns)
            sharpe = (
                ((mean_ret - RISK_FREE_RATE_DAILY) / daily_vol) * math.sqrt(TRADING_DAYS_PER_YEAR)
                if daily_vol > 0
                else None
            )
            mdd = _max_drawdown(prices_only)
        else:
            annualized_vol = None
            total_ret = None
            sharpe = None
            mdd = None

        per_asset.append(
            AssetPerformance(
                coin_id=h.coin_id,
                symbol=h.symbol,
                name=h.name,
                volatility=annualized_vol,
                return_percent=total_ret,
                sharpe=sharpe,
                max_drawdown=mdd,
            )
        )

    # --- Correlation matrix (from aligned daily returns) ---
    # Interpolate every asset onto the same timestamp grid (using the longest series).
    if price_series:
        # pick the coin with the most points as reference
        ref_coin = max(price_series.items(), key=lambda kv: len(kv[1]))[0]
        ref_times = [t for t, _ in price_series[ref_coin]]
    else:
        ref_times = []

    def align(series: list[tuple[int, float]]) -> list[float]:
        if not series:
            return []
        i = 0
        out = []
        for t in ref_times:
            while i + 1 < len(series) and series[i + 1][0] <= t:
                i += 1
            out.append(series[i][1])
        return out

    aligned_returns: dict[str, list[float]] = {}
    for coin_id, ts in price_series.items():
        aligned_prices = align(ts)
        aligned_returns[coin_id] = _returns_from_prices(aligned_prices)

    correlation: list[CorrelationCell] = []
    coin_ids = list(aligned_returns.keys())
    for i, a in enumerate(coin_ids):
        for b in coin_ids[i:]:
            if a == b:
                correlation.append(CorrelationCell(a=a, b=b, value=1.0))
            else:
                corr = _pearson(aligned_returns[a], aligned_returns[b])
                correlation.append(CorrelationCell(a=a, b=b, value=round(corr, 4)))

    # --- Portfolio value time series (sum of qty * price_t across holdings) ---
    value_series: list[PerformancePoint] = []
    if ref_times:
        qty_by_coin = {h.coin_id: h.quantity for h in holdings if h.quantity > 0}
        aligned_prices_by_coin = {
            coin_id: align(series) for coin_id, series in price_series.items()
        }
        for idx, t_ms in enumerate(ref_times):
            total = 0.0
            for coin_id, qty in qty_by_coin.items():
                prices = aligned_prices_by_coin.get(coin_id) or []
                if idx < len(prices):
                    total += prices[idx] * qty
            value_series.append(
                PerformancePoint(
                    timestamp=datetime.fromtimestamp(t_ms / 1000, tz=timezone.utc),
                    value=round(total, 4),
                )
            )

    return PortfolioAnalytics(
        portfolio_id=portfolio_id,
        window_days=window_days,
        total_value=summary.market_value,
        total_cost=summary.total_cost,
        unrealized_pnl=summary.unrealized_pnl,
        unrealized_pnl_percent=summary.unrealized_pnl_percent,
        allocations=allocations,
        per_asset=per_asset,
        correlation=correlation,
        value_series=value_series,
    )
