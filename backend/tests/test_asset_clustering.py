"""Unit tests for the asset-clustering pipeline.

We test the deterministic, pure parts of the service:

  * `get_clustering_features` on fully synthetic price series — no network.
  * `label_clusters` against handcrafted centroids covering the canonical
    layout (one stable, one large blue-chip, one mid-cap, one high-risk
    small-cap).
  * `cluster_features_to_assignments` end-to-end on a fabricated set of
    coins — checks reproducibility (random_state=42) and label coverage.

No CoinGecko network calls are made.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from app.services.asset_clustering import (
    CoinFeatures,
    N_CLUSTERS,
    cluster_features_to_assignments,
    get_clustering_features,
    label_clusters,
)


# -------------------- get_clustering_features --------------------


def test_features_constant_price_yields_zero_volatility() -> None:
    """A flat price series → log-returns are all zero → stdev = 0."""
    prices = [100.0] * 31
    rets_self = [0.0] * 89
    btc_rets = [0.01] * 89  # arbitrary
    feat = get_clustering_features(
        coin_id="usdt-like",
        market_cap_usd=1e9,
        daily_prices_30d=prices,
        daily_returns_90d=rets_self,
        btc_returns_90d=btc_rets,
    )
    assert feat.coin_id == "usdt-like"
    assert feat.volatility_30d == 0.0
    assert math.isclose(feat.market_cap_log, math.log10(1e9), rel_tol=1e-9)
    # Correlation of constant 0 with anything is undefined; we coerce to 0.
    assert feat.btc_correlation == 0.0


def test_features_random_walk_volatility_in_expected_range() -> None:
    """A random walk with known sigma should give a stdev close to sigma."""
    rng = np.random.default_rng(seed=123)
    log_steps = rng.normal(loc=0.0, scale=0.05, size=30)  # σ = 5%
    prices = [100.0]
    for s in log_steps:
        prices.append(prices[-1] * math.exp(s))
    feat = get_clustering_features(
        coin_id="walker",
        market_cap_usd=1e10,
        daily_prices_30d=prices,
        daily_returns_90d=[0.0] * 89,
        btc_returns_90d=[0.0] * 89,
    )
    # Should be within a wide tolerance of 0.05 — small sample makes it noisy.
    assert 0.02 < feat.volatility_30d < 0.10


def test_features_perfect_correlation_with_btc() -> None:
    """If a coin's returns equal BTC's, correlation must be ~1.0."""
    rng = np.random.default_rng(seed=42)
    btc_rets = rng.normal(loc=0.0, scale=0.04, size=80).tolist()
    feat = get_clustering_features(
        coin_id="btc-twin",
        market_cap_usd=1e9,
        daily_prices_30d=[100.0] * 31,
        daily_returns_90d=btc_rets,
        btc_returns_90d=btc_rets,
    )
    assert feat.btc_correlation == pytest.approx(1.0, rel=1e-6)


def test_features_market_cap_log_scaling() -> None:
    feat = get_clustering_features(
        coin_id="x",
        market_cap_usd=1e12,
        daily_prices_30d=[1.0] * 31,
        daily_returns_90d=[0.0] * 89,
        btc_returns_90d=[0.0] * 89,
    )
    assert math.isclose(feat.market_cap_log, 12.0, rel_tol=1e-9)


# -------------------- label_clusters --------------------


def test_label_clusters_canonical_layout() -> None:
    """
    Centroids in standardised feature space (vol, mc_log, corr):
      - low vol, low cap, ~0 corr     → stablecoins
      - mid vol, high cap, high corr  → blue_chip
      - mid vol, mid cap, mid corr    → mid_cap
      - high vol, low cap, low corr   → high_risk
    """
    centroids = np.array(
        [
            [-1.5, -0.2,  0.0],   # stable
            [ 0.0,  1.5,  1.0],   # blue_chip
            [ 0.5,  0.0,  0.5],   # mid_cap
            [ 2.0, -1.0, -0.5],   # high_risk
        ]
    )
    labels = label_clusters(centroids)
    assert labels[0] == "stablecoins"
    assert labels[1] == "blue_chip"
    assert labels[2] == "mid_cap"
    assert labels[3] == "high_risk"


def test_label_clusters_unique_labels() -> None:
    rng = np.random.default_rng(seed=7)
    centroids = rng.normal(size=(N_CLUSTERS, 3))
    labels = label_clusters(centroids)
    assert set(labels.values()) == {"stablecoins", "blue_chip", "mid_cap", "high_risk"}
    assert len(labels) == N_CLUSTERS


def test_label_clusters_rejects_wrong_shape() -> None:
    with pytest.raises(ValueError):
        label_clusters(np.zeros((3, 3)))   # only 3 clusters
    with pytest.raises(ValueError):
        label_clusters(np.zeros((4, 1)))   # only 1 feature


# -------------------- end-to-end on synthetic features --------------------


def _synthetic_features() -> list[CoinFeatures]:
    """Hand-crafted feature set with one obvious member per intended cluster.
    Each cluster has 3 members so KMeans actually has work to do."""
    out: list[CoinFeatures] = []

    # Cluster: stablecoins — near-zero volatility, mid market cap, ~0 corr
    for i in range(3):
        out.append(CoinFeatures(
            coin_id=f"stable-{i}",
            volatility_30d=0.001 + i * 0.0005,
            market_cap_log=10.0,
            btc_correlation=0.0,
        ))

    # Cluster: blue_chip — moderate volatility, very high market cap, high corr
    for i in range(3):
        out.append(CoinFeatures(
            coin_id=f"blue-{i}",
            volatility_30d=0.04 + i * 0.001,
            market_cap_log=12.5 + i * 0.05,
            btc_correlation=0.85 + i * 0.01,
        ))

    # Cluster: mid_cap — medium vol/cap/corr
    for i in range(3):
        out.append(CoinFeatures(
            coin_id=f"mid-{i}",
            volatility_30d=0.06 + i * 0.002,
            market_cap_log=10.5 + i * 0.05,
            btc_correlation=0.55 + i * 0.01,
        ))

    # Cluster: high_risk — high volatility, low market cap, weak corr
    for i in range(3):
        out.append(CoinFeatures(
            coin_id=f"risk-{i}",
            volatility_30d=0.12 + i * 0.005,
            market_cap_log=7.5 + i * 0.05,
            btc_correlation=0.3 + i * 0.01,
        ))

    return out


def test_end_to_end_clustering_assigns_all_four_labels() -> None:
    features = _synthetic_features()
    assignments, centroids = cluster_features_to_assignments(features)

    assert len(assignments) == len(features)
    assert centroids.shape == (N_CLUSTERS, 3)
    label_set = {label for _, _, label in assignments}
    assert label_set == {"stablecoins", "blue_chip", "mid_cap", "high_risk"}


def test_end_to_end_clustering_is_reproducible() -> None:
    """Same input → same labels (random_state=42 fixed)."""
    f = _synthetic_features()
    a1, _ = cluster_features_to_assignments(f)
    a2, _ = cluster_features_to_assignments(f)
    pairs1 = [(x.coin_id, lab) for x, _, lab in a1]
    pairs2 = [(x.coin_id, lab) for x, _, lab in a2]
    assert pairs1 == pairs2


def test_clustering_assigns_obvious_members_to_correct_cluster() -> None:
    features = _synthetic_features()
    assignments, _ = cluster_features_to_assignments(features)
    label_for = {f.coin_id: lab for f, _, lab in assignments}

    # The synthetic groups are well-separated; expect coins to land in their group
    assert label_for["stable-0"] == "stablecoins"
    assert label_for["blue-0"] == "blue_chip"
    assert label_for["risk-0"] == "high_risk"
    assert label_for["mid-0"] == "mid_cap"


def test_clustering_rejects_too_few_coins() -> None:
    with pytest.raises(ValueError):
        cluster_features_to_assignments(_synthetic_features()[:3])
