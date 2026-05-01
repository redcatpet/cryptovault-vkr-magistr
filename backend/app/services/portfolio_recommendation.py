"""Portfolio-recommendation service.

Combines:
  * the user's risk profile (CONSERVATIVE / MODERATE / AGGRESSIVE), and
  * the current asset-cluster assignments (stablecoins / blue_chip /
    mid_cap / high_risk),

into a target allocation vector and a list of concrete actions
("уменьшите долю high_risk на N%, продайте M USD"). The service is
the main consumer of both Stage 1 (risk profiling) and Stage 2
(asset clustering).

Mathematics:

  Let v_target ∈ R⁴ be the target allocation by cluster (a probability
  vector) and v_current ∈ R⁴ the user's current portfolio allocation by
  cluster.

  Per-cluster deviation:   d_i = v_target_i − v_current_i
  Total deviation (L1):    ||v_target − v_current||₁ = Σ |d_i|

  An action is generated for each cluster with |d_i| ≥ MIN_REBALANCE
  (default 0.02 = 2%). For positive d_i we recommend buying that cluster;
  for negative d_i we recommend selling.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Mapping

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.coingecko import CoinGeckoError, get_coingecko
from app.models.asset_cluster import AssetCluster
from app.models.portfolio import Holding
from app.models.risk_profile import RiskProfile, RiskProfileType
from app.services import portfolio_service, risk_profiling


# --- Target allocations per profile type --------------------------------

CLUSTER_LABELS = ("stablecoins", "blue_chip", "mid_cap", "high_risk")

TARGET_ALLOCATIONS: dict[RiskProfileType, dict[str, float]] = {
    RiskProfileType.CONSERVATIVE: {
        "stablecoins": 0.6,
        "blue_chip": 0.3,
        "mid_cap": 0.1,
        "high_risk": 0.0,
    },
    RiskProfileType.MODERATE: {
        "stablecoins": 0.3,
        "blue_chip": 0.4,
        "mid_cap": 0.2,
        "high_risk": 0.1,
    },
    RiskProfileType.AGGRESSIVE: {
        "stablecoins": 0.1,
        "blue_chip": 0.3,
        "mid_cap": 0.3,
        "high_risk": 0.3,
    },
}


# Minimum absolute deviation that produces an action (avoid noise rebalances).
MIN_REBALANCE = 0.02   # 2 percentage points


# --- Result types -------------------------------------------------------


@dataclass
class ClusterAllocation:
    """One cell of the allocation vector."""
    label: str
    weight: float          # 0..1
    market_value: float    # in user's display currency, sum across cluster


@dataclass
class ClusterDeviation:
    """Comparison row used for the recommendation table."""
    label: str
    target: float
    current: float
    delta: float           # target − current; positive = under-allocated


@dataclass
class ActionItem:
    """A concrete rebalancing instruction."""
    cluster_label: str
    action: str            # "buy" | "sell"
    amount_currency: float # absolute monetary amount (user's display currency)
    amount_pct: float      # percentage points to shift (positive)
    note: str              # human-readable explanation


@dataclass
class RecommendationResult:
    profile_type: RiskProfileType
    portfolio_id: int
    portfolio_value: float
    target: list[ClusterAllocation]
    current: list[ClusterAllocation]
    deviations: list[ClusterDeviation]
    actions: list[ActionItem]
    unclassified_value: float = 0.0   # USD value sitting in coins with no cluster yet
    unclassified_coin_ids: list[str] = field(default_factory=list)


# --- Implementation -----------------------------------------------------


def _zero_buckets() -> dict[str, float]:
    return {label: 0.0 for label in CLUSTER_LABELS}


def get_current_allocation(
    holdings: list[Holding],
    cluster_by_coin: Mapping[str, str],
) -> tuple[dict[str, float], dict[str, float], float, list[str]]:
    """Aggregate per-coin holdings into per-cluster buckets.

    Returns:
      (by_cluster_value, by_cluster_weight, total_value_classified,
       unclassified_coin_ids)

    Coins that do not yet have a cluster assignment go into a separate
    "unclassified" bucket — the caller decides whether to surface them.

    `holdings` is expected to carry a `current_price`-equivalent enough
    to compute USD market value. We pass in the already-priced
    HoldingWithMarket objects from `portfolio_service.build_summary`.
    """
    buckets = _zero_buckets()
    unclassified_total = 0.0
    unclassified_ids: list[str] = []

    for h in holdings:
        market_value = float(getattr(h, "market_value", 0.0) or 0.0)
        if market_value <= 0:
            # Either price unavailable or position closed; ignore.
            continue
        label = cluster_by_coin.get(h.coin_id)
        if label is None:
            unclassified_total += market_value
            unclassified_ids.append(h.coin_id)
            continue
        buckets[label] = buckets.get(label, 0.0) + market_value

    classified_total = sum(buckets.values())
    if classified_total > 0:
        weights = {k: v / classified_total for k, v in buckets.items()}
    else:
        weights = _zero_buckets()
    return buckets, weights, classified_total, unclassified_ids


def _build_actions(
    deviations: list[ClusterDeviation],
    portfolio_value: float,
) -> list[ActionItem]:
    """Build concrete rebalancing instructions.

    Empty portfolio (portfolio_value == 0): we emit no actions because
    there's nothing to redistribute. The UI surfaces the target
    allocation alone, so a new user has a reference distribution while
    building their first portfolio.
    """
    if portfolio_value <= 0:
        return []
    actions: list[ActionItem] = []
    for d in deviations:
        if abs(d.delta) < MIN_REBALANCE:
            continue
        amt_money = abs(d.delta) * portfolio_value
        if d.delta > 0:
            # under-allocated → buy
            actions.append(ActionItem(
                cluster_label=d.label,
                action="buy",
                amount_currency=round(amt_money, 2),
                amount_pct=round(abs(d.delta) * 100, 2),
                note=(
                    f"Увеличить долю «{d.label}» на "
                    f"{round(abs(d.delta) * 100, 2)} п.п.: докупить активов "
                    f"этого кластера на ~{round(amt_money, 2)} (в валюте "
                    f"отображения портфеля)."
                ),
            ))
        else:
            actions.append(ActionItem(
                cluster_label=d.label,
                action="sell",
                amount_currency=round(amt_money, 2),
                amount_pct=round(abs(d.delta) * 100, 2),
                note=(
                    f"Сократить долю «{d.label}» на "
                    f"{round(abs(d.delta) * 100, 2)} п.п.: продать активов "
                    f"этого кластера на ~{round(amt_money, 2)} (в валюте "
                    f"отображения портфеля)."
                ),
            ))

    # Order: largest |delta| first so the user sees biggest moves up top.
    actions.sort(key=lambda a: a.amount_pct, reverse=True)
    return actions


def build_recommendation(
    profile_type: RiskProfileType,
    portfolio_id: int,
    holdings: list,            # HoldingWithMarket dataclass-likes
    cluster_by_coin: Mapping[str, str],
) -> RecommendationResult:
    """Pure assembly of the recommendation result. No I/O. Used both by
    the live endpoint and by unit tests.

    `holdings` is a list of objects that have `.coin_id` and
    `.market_value` attributes (matches HoldingWithMarket from
    portfolio_service)."""
    target = TARGET_ALLOCATIONS[profile_type]

    by_cluster_value, by_cluster_weight, classified_total, unclass_ids = (
        get_current_allocation(holdings, cluster_by_coin)
    )

    target_alloc = [
        ClusterAllocation(
            label=label,
            weight=target[label],
            market_value=target[label] * classified_total,
        )
        for label in CLUSTER_LABELS
    ]
    current_alloc = [
        ClusterAllocation(
            label=label,
            weight=by_cluster_weight.get(label, 0.0),
            market_value=by_cluster_value.get(label, 0.0),
        )
        for label in CLUSTER_LABELS
    ]
    deviations = [
        ClusterDeviation(
            label=label,
            target=target[label],
            current=by_cluster_weight.get(label, 0.0),
            delta=target[label] - by_cluster_weight.get(label, 0.0),
        )
        for label in CLUSTER_LABELS
    ]
    actions = _build_actions(deviations, classified_total)

    unclassified_value = sum(
        float(getattr(h, "market_value", 0.0) or 0.0)
        for h in holdings
        if h.coin_id in unclass_ids
    )

    return RecommendationResult(
        profile_type=profile_type,
        portfolio_id=portfolio_id,
        portfolio_value=classified_total,
        target=target_alloc,
        current=current_alloc,
        deviations=deviations,
        actions=actions,
        unclassified_value=unclassified_value,
        unclassified_coin_ids=unclass_ids,
    )


# --- Live endpoint adapter ---------------------------------------------


async def get_recommendation(
    db: AsyncSession,
    user,
    portfolio_id: int,
) -> RecommendationResult:
    """Live recommendation: pulls the user's risk profile, the portfolio
    summary (which prices everything in user's display currency), and
    the current cluster table — then assembles the result.

    Raises 400 if no risk profile yet, 404 if the portfolio doesn't
    belong to the user (handled inside portfolio_service).
    """
    rp = await risk_profiling.get_profile(db, user)
    if rp is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Сначала пройдите тест риск-профилирования: GET /risk-profile/questions"
            ),
        )

    summary = await portfolio_service.build_summary(db, user, portfolio_id)

    # Cluster lookup
    rows = await db.scalars(select(AssetCluster))
    cluster_by_coin: dict[str, str] = {
        r.coin_id: r.cluster_label for r in rows.all()
    }

    return build_recommendation(
        profile_type=rp.profile_type,
        portfolio_id=portfolio_id,
        holdings=summary.holdings,
        cluster_by_coin=cluster_by_coin,
    )
