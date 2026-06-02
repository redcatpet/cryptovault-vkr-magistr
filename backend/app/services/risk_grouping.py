"""Risk-grouping service.

Computes annualised volatility for each security in the analysable universe
(Moscow Exchange IMOEX index constituents by default) and classifies them
into three risk groups by the Q33 / Q67 quantiles of the σ distribution.

This implements the model from the thesis (gl. 1.3):

  rₜ = ln(Pₜ / Pₜ₋₁)                       — daily log-return     (eq. 1.1)
  σᵢ = std(rₜ) · √252                       — annualised σ         (eq. 1.2)
  Q33, Q67 — quantile cut-offs over {σᵢ}    — (eq. 1.4-1.7)
  group(σᵢ) ∈ {low, mid, high}              — (eq. 1.9)

It also defines the per-profile *maximum admissible volatility* σ_p^max used
by the recommendation engine:

    σ_CONSERVATIVE^max = Q33      (low-risk band ceiling)
    σ_MODERATE^max     = Q67      (mid-risk band ceiling)
    σ_AGGRESSIVE^max   = σ_max    (no effective ceiling)

The service is structured so that ``compute_volatility`` and ``classify_groups``
are pure functions, testable on synthetic data without any network calls.
``run_risk_grouping`` orchestrates the live refresh.
"""

from __future__ import annotations

import asyncio
import math
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Sequence

import numpy as np
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.db.session import AsyncSessionLocal
from app.integrations.moex import MoexError, MoexRateLimited, get_moex
from app.models.asset_risk_group import AssetRiskGroup
from app.models.risk_profile import RiskProfileType

logger = get_logger(__name__)


# --- Configuration --------------------------------------------------------

TRADING_DAYS_PER_YEAR = 252
MIN_SAMPLE_DAYS = 30          # need at least 30 returns to be meaningful
HISTORY_DAYS = 365            # fetch one year of dailies per ticker

# Be polite to ISS — at most ~5 req/s.
REQUEST_DELAY_SECONDS = 0.25

RISK_GROUPS = ("low", "mid", "high")


# --- Pure computations ---------------------------------------------------


@dataclass(frozen=True)
class SecurityVolatility:
    ticker: str
    volatility_annualised: float
    sample_size_days: int


def _log_returns(prices: Sequence[float]) -> np.ndarray:
    arr = np.asarray(prices, dtype=float)
    arr = arr[arr > 0]
    if arr.size < 2:
        return np.array([], dtype=float)
    return np.log(arr[1:] / arr[:-1])


def compute_volatility(prices: Sequence[float]) -> tuple[float, int]:
    """Return (σ_annualised, sample_size_days)."""
    rets = _log_returns(prices)
    if rets.size < 2:
        return 0.0, int(rets.size)
    sigma_daily = float(np.std(rets, ddof=1))
    return sigma_daily * math.sqrt(TRADING_DAYS_PER_YEAR), int(rets.size)


def classify_groups(
    volatilities: list[SecurityVolatility],
) -> tuple[list[tuple[SecurityVolatility, str]], float, float]:
    """Apply the Q33/Q67 cut-off rule to a list of (ticker, σ).

    Returns:
        assignments — list of (security, risk_group ∈ {low, mid, high})
        q33, q67    — the empirical quantile cut-offs
    """
    if len(volatilities) < 3:
        raise ValueError(
            f"need at least 3 securities to define risk bands, got {len(volatilities)}"
        )
    sigmas = np.array([v.volatility_annualised for v in volatilities], dtype=float)
    # numpy quantile uses linear interpolation by default — closest to the
    # textbook quantile definition. (eq. 1.4-1.7 in the thesis.)
    q33 = float(np.quantile(sigmas, 1.0 / 3.0))
    q67 = float(np.quantile(sigmas, 2.0 / 3.0))

    assignments: list[tuple[SecurityVolatility, str]] = []
    for v in volatilities:
        if v.volatility_annualised <= q33:
            grp = "low"
        elif v.volatility_annualised <= q67:
            grp = "mid"
        else:
            grp = "high"
        assignments.append((v, grp))
    return assignments, q33, q67


def group_for_volatility(sigma: float, q33: float, q67: float) -> str:
    """Classify one security against already-computed universe quantiles."""
    if sigma <= q33:
        return "low"
    if sigma <= q67:
        return "mid"
    return "high"


def admissible_volatility_for_profile(
    profile: RiskProfileType, q33: float, q67: float, sigma_max: float
) -> float:
    """σ_p^max — ceiling of admissible annualised volatility per profile.

    Defined relative to the empirical distribution of the analysable universe
    (so it adapts when the universe changes), per the thesis (gl. 1.3).
    """
    if profile == RiskProfileType.CONSERVATIVE:
        return q33
    if profile == RiskProfileType.MODERATE:
        return q67
    # AGGRESSIVE — no effective ceiling.
    return sigma_max


# --- Orchestrator --------------------------------------------------------


async def _gather_volatilities(
    cli, tickers: list[str]
) -> list[SecurityVolatility]:
    """Pull 1-year daily candles for each ticker, compute σ_annualised."""
    out: list[SecurityVolatility] = []
    for t in tickers:
        try:
            candles = await cli.get_history_candles(t, days=HISTORY_DAYS)
        except (MoexError, MoexRateLimited) as exc:
            logger.warning("risk_grouping.history_failed", ticker=t, error=str(exc))
            continue
        finally:
            await asyncio.sleep(REQUEST_DELAY_SECONDS)
        prices = [c["close"] for c in candles if c.get("close")]
        sigma, n = compute_volatility(prices)
        if n < MIN_SAMPLE_DAYS:
            logger.info(
                "risk_grouping.thin_sample", ticker=t, samples=n, min=MIN_SAMPLE_DAYS,
            )
            continue
        out.append(
            SecurityVolatility(
                ticker=t, volatility_annualised=sigma, sample_size_days=n
            )
        )
    return out


async def run_risk_grouping(index: str | None = None) -> int:
    """Refresh AssetRiskGroup for the constituents of the given index.

    Default index — IMOEX (from settings). Returns the number of rows saved.
    """
    cli = get_moex()
    idx = index or settings.moex_index

    try:
        constituents = await cli.list_index_securities(index=idx)
    except (MoexError, MoexRateLimited):
        logger.exception("risk_grouping.index_failed", index=idx)
        return 0

    tickers = [c["ticker"] for c in constituents if c.get("ticker")]
    if len(tickers) < 3:
        logger.warning(
            "risk_grouping.too_few_constituents", index=idx, count=len(tickers)
        )
        return 0

    started = time.time()
    vols = await _gather_volatilities(cli, tickers)
    if len(vols) < 3:
        logger.warning("risk_grouping.too_few_volatilities", count=len(vols))
        return 0

    assignments, q33, q67 = classify_groups(vols)
    now = datetime.now(timezone.utc)

    async with AsyncSessionLocal() as db:
        # Full refresh — the universe is small and the rule is global.
        await db.execute(delete(AssetRiskGroup))
        for sv, group in assignments:
            db.add(
                AssetRiskGroup(
                    ticker=sv.ticker,
                    risk_group=group,
                    volatility_annualised=sv.volatility_annualised,
                    sample_size_days=sv.sample_size_days,
                    updated_at_run=now,
                )
            )
        await db.commit()

    logger.info(
        "risk_grouping.completed",
        index=idx,
        n=len(assignments),
        q33=round(q33, 4),
        q67=round(q67, 4),
        elapsed_s=round(time.time() - started, 1),
    )
    return len(assignments)


# --- DB helpers ----------------------------------------------------------


async def list_risk_groups(db: AsyncSession) -> list[AssetRiskGroup]:
    result = await db.scalars(
        select(AssetRiskGroup).order_by(
            AssetRiskGroup.risk_group, AssetRiskGroup.volatility_annualised
        )
    )
    return list(result.all())


async def get_risk_group_for(
    db: AsyncSession, ticker: str
) -> AssetRiskGroup | None:
    return await db.get(AssetRiskGroup, ticker.upper())


async def classify_ticker_against_universe(
    db: AsyncSession,
    ticker: str,
    *,
    q33: float,
    q67: float,
) -> AssetRiskGroup | None:
    """Classify one portfolio holding against the index-derived risk scale.

    The scheduled job persists only the default IMOEX universe. Per the thesis,
    portfolio securities do not have to be index constituents: when a holding is
    missing from the persisted universe, compute its own volatility and compare
    it with the index Q33/Q67 thresholds without adding it to the universe.
    """
    ticker = ticker.upper()
    existing = await get_risk_group_for(db, ticker)
    if existing is not None:
        return existing

    cli = get_moex()
    try:
        candles = await cli.get_history_candles(ticker, days=HISTORY_DAYS)
    except (MoexError, MoexRateLimited) as exc:
        logger.warning("risk_grouping.holding_history_failed", ticker=ticker, error=str(exc))
        return None

    prices = [c["close"] for c in candles if c.get("close")]
    sigma, n = compute_volatility(prices)
    if n < MIN_SAMPLE_DAYS or sigma <= 0:
        logger.info(
            "risk_grouping.holding_thin_sample",
            ticker=ticker,
            samples=n,
            min=MIN_SAMPLE_DAYS,
        )
        return None

    return AssetRiskGroup(
        ticker=ticker,
        risk_group=group_for_volatility(sigma, q33, q67),
        volatility_annualised=sigma,
        sample_size_days=n,
        updated_at_run=datetime.now(timezone.utc),
    )


async def is_risk_group_table_empty(db: AsyncSession) -> bool:
    from sqlalchemy import func
    cnt = await db.scalar(select(func.count(AssetRiskGroup.ticker)))
    return (cnt or 0) == 0


async def get_universe_quantiles(db: AsyncSession) -> tuple[float, float, float] | None:
    """Return (q33, q67, sigma_max) computed across all stored risk groups,
    or None if the table is empty."""
    rows = await db.scalars(select(AssetRiskGroup.volatility_annualised))
    sigmas = [float(s) for s in rows.all()]
    if len(sigmas) < 3:
        return None
    arr = np.array(sigmas, dtype=float)
    return (
        float(np.quantile(arr, 1 / 3)),
        float(np.quantile(arr, 2 / 3)),
        float(arr.max()),
    )
