"""Portfolio-recommendation service.

Combines:
  * the user's risk profile (CONSERVATIVE / MODERATE / AGGRESSIVE), and
  * the annualised volatility & risk group of each security in the portfolio,

into a target weight vector and a list of concrete rebalancing actions
("уменьшите долю SBER на N%, продайте M ₽").

This implements the model from the thesis (gl. 1.3, eq. 1.3-1.12):

  fᵢ  = min(1, σ_p^max / σᵢ)              — admissibility coefficient (eq. 1.3)
  w̃ᵢ = fᵢ / σᵢ                           — inv-vol × admissibility   (eq. 1.5)
  wᵢ  = w̃ᵢ / Σⱼ w̃ⱼ                       — normalised target weight  (eq. 1.6)

  Where σ_p^max — admissible volatility per profile — is derived from the
  quantile distribution of the analysable universe (see risk_grouping
  service).

  Special case (eq. 1.4): if ALL portfolio holdings have σᵢ > σ_p^max
  (M_p = ∅), the system still computes inv-vol weights so the user sees
  a "least-risky-of-available" distribution, but flags the portfolio with
  a warning that no admissible structure can be formed without adding
  lower-volatility assets.

There is no fixed target-allocation table: targets are derived per portfolio
from the volatilities of the user's actual holdings.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Mapping

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset_risk_group import AssetRiskGroup
from app.models.risk_profile import RiskProfileType
from app.services import portfolio_service, risk_profiling
from app.services.risk_grouping import (
    admissible_volatility_for_profile,
    classify_ticker_against_universe,
    get_universe_quantiles,
)


# Minimum absolute deviation that produces a rebalance action (2 percentage points).
MIN_REBALANCE = 0.02


# --- Result types -------------------------------------------------------


@dataclass
class HoldingTarget:
    ticker: str
    name: str
    quantity: int
    volatility_annualised: float
    risk_group: str
    f_coef: float          # fᵢ = min(1, σ_p^max / σᵢ)
    w_tilde: float         # raw inv-vol × admissibility
    target_weight: float   # normalised wᵢ
    current_weight: float
    target_value: float    # in user's display currency
    current_value: float
    delta_weight: float    # target - current


@dataclass
class ActionItem:
    ticker: str
    name: str
    action: str            # "buy" | "sell"
    shares: int            # whole shares only
    current_price: float
    amount_currency: float
    amount_pct: float      # absolute percentage points to shift
    note: str


@dataclass
class RecommendationResult:
    profile_type: RiskProfileType
    portfolio_id: int
    portfolio_value: float
    sigma_p_max: float                 # admissible σ for this profile
    universe_q33: float
    universe_q67: float
    universe_sigma_max: float
    holdings: list[HoldingTarget]
    actions: list[ActionItem]
    all_holdings_exceed_admissible: bool = False
    unclassified_value: float = 0.0
    unclassified_tickers: list[str] = field(default_factory=list)


# --- Pure assembly -------------------------------------------------------


def _build_actions(
    holdings: list[HoldingTarget],
    portfolio_value: float,
) -> list[ActionItem]:
    if portfolio_value <= 0:
        return []
    out: list[ActionItem] = []
    for h in holdings:
        if abs(h.delta_weight) < MIN_REBALANCE:
            continue
        if h.quantity <= 0 or h.current_value <= 0:
            continue
        current_price = h.current_value / h.quantity
        if current_price <= 0:
            continue

        target_delta = h.target_value - h.current_value
        raw_shares = abs(target_delta) / current_price
        candidates = {
            int(math.floor(raw_shares)),
            int(math.ceil(raw_shares)),
        }
        if h.delta_weight < 0:
            candidates = {min(max(c, 0), h.quantity) for c in candidates}
        else:
            candidates = {max(c, 0) for c in candidates}
        candidates.discard(0)
        if not candidates:
            continue

        def residual(shares_count: int) -> float:
            after_value = (
                h.current_value + shares_count * current_price
                if h.delta_weight > 0
                else h.current_value - shares_count * current_price
            )
            return abs(after_value - h.target_value)

        shares = min(candidates, key=lambda c: (residual(c), c))
        if shares <= 0:
            continue
        amt = shares * current_price
        pct = round((amt / portfolio_value) * 100, 2)
        if h.delta_weight > 0:
            out.append(ActionItem(
                ticker=h.ticker,
                name=h.name,
                action="buy",
                shares=shares,
                current_price=round(current_price, 2),
                amount_currency=round(amt, 2),
                amount_pct=pct,
                note=(
                    f"Увеличить долю «{h.ticker}» примерно на {pct}%: "
                    f"докупить {shares} шт. на ~{round(amt, 2)} ₽."
                ),
            ))
        else:
            out.append(ActionItem(
                ticker=h.ticker,
                name=h.name,
                action="sell",
                shares=shares,
                current_price=round(current_price, 2),
                amount_currency=round(amt, 2),
                amount_pct=pct,
                note=(
                    f"Сократить долю «{h.ticker}» примерно на {pct}%: "
                    f"продать {shares} шт. на ~{round(amt, 2)} ₽."
                ),
            ))
    out.sort(key=lambda a: a.amount_pct, reverse=True)
    return out


def build_recommendation(
    *,
    profile_type: RiskProfileType,
    portfolio_id: int,
    holdings: list,                     # HoldingWithMarket dataclass-likes
    risk_data: Mapping[str, AssetRiskGroup],
    q33: float,
    q67: float,
    sigma_max: float,
) -> RecommendationResult:
    """Pure recommendation assembly. No I/O. Reused by tests."""

    sigma_p_max = admissible_volatility_for_profile(
        profile_type, q33=q33, q67=q67, sigma_max=sigma_max
    )

    # Separate classified vs unclassified positions.
    classified: list[tuple[object, AssetRiskGroup]] = []
    unclassified_tickers: list[str] = []
    unclassified_value = 0.0
    for h in holdings:
        mv = float(getattr(h, "market_value", 0.0) or 0.0)
        if mv <= 0:
            continue
        rg = risk_data.get(getattr(h, "ticker"))
        if rg is None or rg.volatility_annualised <= 0:
            unclassified_tickers.append(getattr(h, "ticker"))
            unclassified_value += mv
            continue
        classified.append((h, rg))

    if not classified:
        return RecommendationResult(
            profile_type=profile_type,
            portfolio_id=portfolio_id,
            portfolio_value=0.0,
            sigma_p_max=sigma_p_max,
            universe_q33=q33,
            universe_q67=q67,
            universe_sigma_max=sigma_max,
            holdings=[],
            actions=[],
            unclassified_value=unclassified_value,
            unclassified_tickers=unclassified_tickers,
        )

    classified_value = sum(float(h.market_value) for h, _ in classified)

    # Eq. 1.3 / 1.5: f, w̃
    rows: list[dict] = []
    for h, rg in classified:
        sigma_i = float(rg.volatility_annualised)
        f_i = min(1.0, sigma_p_max / sigma_i) if sigma_i > 0 else 0.0
        w_tilde = f_i / sigma_i if sigma_i > 0 else 0.0
        rows.append({
            "h": h,
            "rg": rg,
            "sigma": sigma_i,
            "f": f_i,
            "w_tilde": w_tilde,
        })

    # Eq. 1.4: M_p — set of admissible holdings; if empty, fall back to inv-vol
    # of available securities and flag the warning.
    admissible = [r for r in rows if r["sigma"] <= sigma_p_max]
    all_exceed = len(admissible) == 0
    if all_exceed:
        # Fall back: ignore f, use pure inverse-volatility weights.
        for r in rows:
            r["w_tilde"] = 1.0 / r["sigma"] if r["sigma"] > 0 else 0.0

    # Eq. 1.6: normalise
    total = sum(r["w_tilde"] for r in rows) or 1.0
    for r in rows:
        r["w"] = r["w_tilde"] / total

    out_holdings: list[HoldingTarget] = []
    for r in rows:
        h = r["h"]
        mv = float(h.market_value)
        current_weight = mv / classified_value if classified_value > 0 else 0.0
        target_value = r["w"] * classified_value
        out_holdings.append(HoldingTarget(
            ticker=h.ticker,
            name=getattr(h, "name", h.ticker),
            quantity=int(float(getattr(h, "quantity", 0) or 0)),
            volatility_annualised=r["sigma"],
            risk_group=r["rg"].risk_group,
            f_coef=r["f"],
            w_tilde=r["w_tilde"],
            target_weight=r["w"],
            current_weight=current_weight,
            target_value=target_value,
            current_value=mv,
            delta_weight=r["w"] - current_weight,
        ))
    # Largest |Δw| first.
    out_holdings.sort(key=lambda x: abs(x.delta_weight), reverse=True)

    actions = _build_actions(out_holdings, classified_value)

    return RecommendationResult(
        profile_type=profile_type,
        portfolio_id=portfolio_id,
        portfolio_value=classified_value,
        sigma_p_max=sigma_p_max,
        universe_q33=q33,
        universe_q67=q67,
        universe_sigma_max=sigma_max,
        holdings=out_holdings,
        actions=actions,
        all_holdings_exceed_admissible=all_exceed,
        unclassified_value=unclassified_value,
        unclassified_tickers=unclassified_tickers,
    )


# --- Live endpoint adapter ---------------------------------------------


async def get_recommendation(
    db: AsyncSession,
    user,
    portfolio_id: int,
) -> RecommendationResult:
    """Live recommendation: pulls risk profile + portfolio summary + universe
    quantiles + per-ticker risk groups, then assembles the result."""

    rp = await risk_profiling.get_profile(db, user)
    if rp is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Сначала пройдите тест риск-профилирования: "
                "GET /risk-profile/questions"
            ),
        )

    summary = await portfolio_service.build_summary(db, user, portfolio_id)

    quantiles = await get_universe_quantiles(db)
    if quantiles is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Анализируемая выборка ещё не рассчитана. Попробуйте через "
                "несколько минут — фоновый воркер обновляет риск-группы."
            ),
        )
    q33, q67, sigma_max = quantiles

    rows = await db.scalars(select(AssetRiskGroup))
    risk_data: dict[str, AssetRiskGroup] = {r.ticker: r for r in rows.all()}

    # Fill gaps for actual portfolio holdings. The persisted rows remain the
    # index-derived universe; non-index holdings are classified transiently
    # against the index Q33/Q67 thresholds and must not shift those thresholds.
    for h in summary.holdings:
        ticker = getattr(h, "ticker", "").upper()
        if ticker and ticker not in risk_data:
            row = await classify_ticker_against_universe(db, ticker, q33=q33, q67=q67)
            if row is not None:
                risk_data[ticker] = row

    return build_recommendation(
        profile_type=rp.profile_type,
        portfolio_id=portfolio_id,
        holdings=summary.holdings,
        risk_data=risk_data,
        q33=q33,
        q67=q67,
        sigma_max=sigma_max,
    )
