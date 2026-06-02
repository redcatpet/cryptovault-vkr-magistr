"""Analytics service: compute returns, volatility, correlation, Sharpe, drawdown.

Domain: securities of the Moscow Exchange (TQBR board, RUB).
Volatility is annualised with 252 trading days per year (eq. 1.2 of the thesis).
Sharpe is reported with risk-free rate = 0 as an aggregate informational
metric; the thesis explicitly excludes Sharpe from the recommendation engine.
"""

from __future__ import annotations

import asyncio
import math
from datetime import datetime, timezone
from typing import Iterable

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.integrations.moex import MoexError, get_moex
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

TRADING_DAYS_PER_YEAR = 252
RISK_FREE_RATE_DAILY = 0.0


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
    return max_dd * 100


async def compute_analytics(
    db: AsyncSession, user: User, portfolio_id: int, window_days: int = 30
) -> PortfolioAnalytics:
    summary = await portfolio_service.build_summary(db, user, portfolio_id)
    holdings = summary.holdings
    cli = get_moex()

    # --- Allocation slices ---
    allocations = [
        AllocationSlice(
            ticker=h.ticker,
            name=h.name,
            market_value=h.market_value or 0.0,
            allocation_percent=h.allocation_percent or 0.0,
        )
        for h in holdings
        if (h.market_value or 0) > 0
    ]

    # --- Per-asset historical analytics + portfolio value series ---
    per_asset: list[AssetPerformance] = []
    price_series: dict[str, list[tuple[str, float]]] = {}

    active_holdings = [h for h in holdings if h.quantity > 0]

    async def _fetch(h):
        try:
            candles = await cli.get_history_candles(h.ticker, days=window_days)
        except MoexError as exc:
            logger.debug("analytics.candles_failed", ticker=h.ticker, error=str(exc))
            candles = []
        return h, candles

    fetched = (
        await asyncio.gather(*[_fetch(h) for h in active_holdings])
        if active_holdings
        else []
    )

    for h, candles in fetched:
        timed_prices = [
            (str(c["date"]), float(c["close"]))
            for c in candles
            if c.get("close") and c.get("date")
        ]
        price_series[h.ticker] = timed_prices

        prices_only = [p[1] for p in timed_prices]
        if len(prices_only) >= 2:
            returns = _returns_from_prices(prices_only)
            daily_vol = _std(returns)
            annualized_vol = daily_vol * math.sqrt(TRADING_DAYS_PER_YEAR) * 100
            total_ret = (prices_only[-1] - prices_only[0]) / prices_only[0] * 100
            mean_ret = _mean(returns)
            sharpe = (
                ((mean_ret - RISK_FREE_RATE_DAILY) / daily_vol)
                * math.sqrt(TRADING_DAYS_PER_YEAR)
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
                ticker=h.ticker,
                name=h.name,
                volatility=annualized_vol,
                return_percent=total_ret,
                sharpe=sharpe,
                max_drawdown=mdd,
            )
        )

    # --- Correlation matrix (from aligned daily returns) ---
    # Align onto the same date grid (longest series wins as reference).
    if price_series:
        ref_ticker = max(price_series.items(), key=lambda kv: len(kv[1]))[0]
        ref_dates = [d for d, _ in price_series[ref_ticker]]
    else:
        ref_dates = []

    def align(series: list[tuple[str, float]]) -> list[float]:
        if not series:
            return []
        index = {d: p for d, p in series}
        last = series[0][1]
        out = []
        for d in ref_dates:
            if d in index:
                last = index[d]
            out.append(last)
        return out

    aligned_returns: dict[str, list[float]] = {}
    for ticker, ts in price_series.items():
        aligned_prices = align(ts)
        aligned_returns[ticker] = _returns_from_prices(aligned_prices)

    correlation: list[CorrelationCell] = []
    tickers = list(aligned_returns.keys())
    for i, a in enumerate(tickers):
        for b in tickers[i:]:
            if a == b:
                correlation.append(CorrelationCell(a=a, b=b, value=1.0))
            else:
                corr = _pearson(aligned_returns[a], aligned_returns[b])
                correlation.append(CorrelationCell(a=a, b=b, value=round(corr, 4)))

    # --- Portfolio value time series ---
    value_series: list[PerformancePoint] = []
    if ref_dates:
        qty_by_ticker = {h.ticker: h.quantity for h in holdings if h.quantity > 0}
        aligned_prices_by_ticker = {
            ticker: align(series) for ticker, series in price_series.items()
        }
        for idx, d in enumerate(ref_dates):
            total = 0.0
            for ticker, qty in qty_by_ticker.items():
                prices = aligned_prices_by_ticker.get(ticker) or []
                if idx < len(prices):
                    total += prices[idx] * qty
            try:
                ts = datetime.fromisoformat(d).replace(tzinfo=timezone.utc)
            except Exception:
                continue
            value_series.append(
                PerformancePoint(timestamp=ts, value=round(total, 4))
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
