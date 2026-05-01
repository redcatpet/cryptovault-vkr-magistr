"""Unit tests for the recommendation builder.

We test the pure assembly function ``build_recommendation`` on three
canonical scenarios:

  1. Empty portfolio — should yield only target allocation rows, every
     deviation = +target_i (under-allocated), with action items in
     descending magnitude order.

  2. Well-balanced (close to target) — small or zero deviations, no
     action items above the rebalance threshold.

  3. Heavily skewed toward high_risk for a CONSERVATIVE profile — must
     produce a ``sell`` action for high_risk and ``buy`` actions for
     stablecoins / blue_chip.
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from app.models.risk_profile import RiskProfileType
from app.services.portfolio_recommendation import (
    CLUSTER_LABELS,
    MIN_REBALANCE,
    TARGET_ALLOCATIONS,
    build_recommendation,
)


# ---------------- helpers ----------------

@dataclass
class HoldingStub:
    """Minimal duck-typed holding (matches the attributes accessed by the
    recommendation builder)."""
    coin_id: str
    market_value: float


# ---------------- scenarios ----------------


def test_empty_portfolio_full_target_deviation() -> None:
    """No holdings → every deviation = target_i, no action items
    (because portfolio_value = 0, action amounts collapse to 0)."""
    res = build_recommendation(
        profile_type=RiskProfileType.MODERATE,
        portfolio_id=1,
        holdings=[],
        cluster_by_coin={},
    )
    assert res.profile_type is RiskProfileType.MODERATE
    assert res.portfolio_value == 0.0
    assert len(res.current) == 4
    for c in res.current:
        assert c.weight == 0.0
        assert c.market_value == 0.0
    target_map = TARGET_ALLOCATIONS[RiskProfileType.MODERATE]
    for d in res.deviations:
        assert d.delta == target_map[d.label]
    # Empty portfolio → no actionable amount (0 monetary value to redistribute)
    assert res.actions == []


def test_balanced_portfolio_no_actions() -> None:
    """Holdings exactly matching the MODERATE target → no rebalances."""
    target = TARGET_ALLOCATIONS[RiskProfileType.MODERATE]
    holdings = [
        HoldingStub("usdt",   target["stablecoins"] * 1000),
        HoldingStub("btc",    target["blue_chip"] * 1000),
        HoldingStub("matic",  target["mid_cap"] * 1000),
        HoldingStub("doge",   target["high_risk"] * 1000),
    ]
    cluster_by_coin = {
        "usdt":  "stablecoins",
        "btc":   "blue_chip",
        "matic": "mid_cap",
        "doge":  "high_risk",
    }
    res = build_recommendation(
        profile_type=RiskProfileType.MODERATE,
        portfolio_id=42,
        holdings=holdings,
        cluster_by_coin=cluster_by_coin,
    )
    assert res.portfolio_value == pytest.approx(1000.0, rel=1e-9)
    # All deviations should be ~0
    for d in res.deviations:
        assert abs(d.delta) < MIN_REBALANCE / 2
    assert res.actions == []


def test_skewed_portfolio_for_conservative_yields_sell_then_buys() -> None:
    """A CONSERVATIVE user holding mostly high_risk must be told to
    SELL high_risk and BUY stablecoins/blue_chip."""
    holdings = [
        HoldingStub("usdt",   100.0),   # 10% stablecoins
        HoldingStub("btc",    100.0),   # 10% blue_chip
        HoldingStub("doge",   800.0),   # 80% high_risk
    ]
    cluster_by_coin = {
        "usdt": "stablecoins",
        "btc":  "blue_chip",
        "doge": "high_risk",
    }
    res = build_recommendation(
        profile_type=RiskProfileType.CONSERVATIVE,
        portfolio_id=7,
        holdings=holdings,
        cluster_by_coin=cluster_by_coin,
    )
    assert res.portfolio_value == pytest.approx(1000.0)
    actions_by_label = {a.cluster_label: a for a in res.actions}

    # high_risk: target 0%, current 80% → sell 80 п.п., 800$ in monetary terms
    assert "high_risk" in actions_by_label
    a = actions_by_label["high_risk"]
    assert a.action == "sell"
    assert a.amount_pct == pytest.approx(80.0, abs=0.01)
    assert a.amount_currency == pytest.approx(800.0, abs=0.5)

    # stablecoins: target 60%, current 10% → buy 50 п.п. (~500$)
    a = actions_by_label["stablecoins"]
    assert a.action == "buy"
    assert a.amount_pct == pytest.approx(50.0, abs=0.01)
    assert a.amount_currency == pytest.approx(500.0, abs=0.5)

    # blue_chip: target 30%, current 10% → buy 20 п.п. (~200$)
    a = actions_by_label["blue_chip"]
    assert a.action == "buy"
    assert a.amount_pct == pytest.approx(20.0, abs=0.01)
    assert a.amount_currency == pytest.approx(200.0, abs=0.5)

    # mid_cap: target 10%, current 0% → buy 10 п.п. (~100$)
    a = actions_by_label["mid_cap"]
    assert a.action == "buy"

    # Largest action first
    assert res.actions[0].cluster_label == "high_risk"


def test_unclassified_coins_are_separated() -> None:
    """A holding whose coin is not in the cluster table goes into
    `unclassified_*` and does NOT pollute the per-cluster numbers."""
    holdings = [
        HoldingStub("usdt",   200.0),
        HoldingStub("unknown_coin", 800.0),
    ]
    cluster_by_coin = {"usdt": "stablecoins"}
    res = build_recommendation(
        profile_type=RiskProfileType.AGGRESSIVE,
        portfolio_id=1,
        holdings=holdings,
        cluster_by_coin=cluster_by_coin,
    )
    # Only USDT counted in classified total
    assert res.portfolio_value == pytest.approx(200.0)
    assert res.unclassified_value == pytest.approx(800.0)
    assert res.unclassified_coin_ids == ["unknown_coin"]


def test_holdings_with_zero_market_value_are_skipped() -> None:
    """Holdings with market_value=0 (e.g. price unavailable) should be
    silently ignored, not break the calculation."""
    holdings = [
        HoldingStub("usdt", 500.0),
        HoldingStub("btc",  500.0),
        HoldingStub("zero", 0.0),
    ]
    cluster_by_coin = {
        "usdt": "stablecoins",
        "btc":  "blue_chip",
        "zero": "mid_cap",
    }
    res = build_recommendation(
        profile_type=RiskProfileType.MODERATE,
        portfolio_id=1,
        holdings=holdings,
        cluster_by_coin=cluster_by_coin,
    )
    assert res.portfolio_value == pytest.approx(1000.0)
    cluster_weights = {c.label: c.weight for c in res.current}
    assert cluster_weights["stablecoins"] == pytest.approx(0.5)
    assert cluster_weights["blue_chip"] == pytest.approx(0.5)
    assert cluster_weights["mid_cap"] == pytest.approx(0.0)


def test_target_allocation_sums_to_one_for_each_profile() -> None:
    """Sanity-check the constants: each target distribution must be a
    valid probability vector (sum to 1.0)."""
    for profile, alloc in TARGET_ALLOCATIONS.items():
        s = sum(alloc.values())
        assert s == pytest.approx(1.0, abs=1e-9), (
            f"{profile.value} target sums to {s}, must be 1.0"
        )
        assert set(alloc.keys()) == set(CLUSTER_LABELS)
