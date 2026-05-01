"""Asset clustering service.

Translates the top-N cryptocurrencies (by market cap) into 4 unsupervised
clusters using K-Means on three features:

  1. **volatility_30d** — standard deviation of daily log-returns over the
     last 30 days (annualisation is unnecessary because we cluster on the
     same time scale across all assets).

  2. **market_cap_log** — log10(market_cap_in_usd). Log-scale because
     market cap spans many orders of magnitude (BTC ~$1e12, micro-caps
     ~$1e6) and a raw scale dominates the metric.

  3. **btc_correlation** — Pearson correlation of daily returns with
     Bitcoin over the last 90 days. Captures whether the asset moves
     with or against the dominant crypto-market regime.

The features are standardised (z-score) via ``StandardScaler`` before
``KMeans(n_clusters=4, random_state=42)`` to make the clustering
reproducible and feature-scale-independent.

Cluster labels (stablecoins / blue_chip / mid_cap / high_risk) are
derived from each cluster centroid in **standardised** feature space:

  * **stablecoins** — the centroid with the lowest standardised volatility.
  * **high_risk**  — the centroid with the highest standardised volatility
                     and a below-median standardised market cap.
  * **blue_chip**  — among the remaining two, the one with the higher
                     standardised market cap.
  * **mid_cap**    — the remaining centroid.

The service is structured so that ``get_clustering_features`` is fully
testable on synthetic data without any network calls. ``run_clustering``
is the orchestrator that pulls live CoinGecko data and saves results.
"""

from __future__ import annotations

import asyncio
import math
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable, Sequence

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.session import AsyncSessionLocal
from app.integrations.coingecko import (
    CoinGeckoError,
    CoinGeckoRateLimited,
    get_coingecko,
)
from app.models.asset_cluster import AssetCluster

logger = get_logger(__name__)


# --- Configuration --------------------------------------------------------

N_CLUSTERS = 4
RANDOM_STATE = 42
DEFAULT_TOP_N = 100  # CoinGecko free tier may force us lower at runtime
MIN_VIABLE_TOP_N = 30
WINDOW_VOL_DAYS = 30
WINDOW_CORR_DAYS = 90

# Inter-request delay to stay well under the 30 req/min CoinGecko free
# tier. The user-given rule is "≥ 2.5s between requests".
REQUEST_DELAY_SECONDS = 2.6

# Backoff schedule for HTTP 429 (rate-limited).
RATE_LIMIT_BACKOFF = [5, 15, 60]


CLUSTER_LABELS = ("stablecoins", "blue_chip", "mid_cap", "high_risk")


# --- Feature engineering --------------------------------------------------


@dataclass(frozen=True)
class CoinFeatures:
    coin_id: str
    volatility_30d: float
    market_cap_log: float
    btc_correlation: float


def _log_returns(prices: Sequence[float]) -> np.ndarray:
    """Compute the log-return series of a price series.

    Returns r_t = ln(p_t / p_{t-1}). The output length is len(prices) - 1.
    """
    arr = np.asarray(prices, dtype=float)
    arr = arr[arr > 0]  # drop bad points
    if arr.size < 2:
        return np.array([], dtype=float)
    return np.log(arr[1:] / arr[:-1])


def _stdev(returns: np.ndarray) -> float:
    if returns.size < 2:
        return 0.0
    return float(np.std(returns, ddof=1))


def _pearson(a: np.ndarray, b: np.ndarray) -> float:
    """Pearson correlation that gracefully degrades to 0 for degenerate inputs."""
    n = min(a.size, b.size)
    if n < 2:
        return 0.0
    a = a[-n:]
    b = b[-n:]
    sa = float(np.std(a, ddof=1))
    sb = float(np.std(b, ddof=1))
    if sa == 0.0 or sb == 0.0:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def get_clustering_features(
    coin_id: str,
    market_cap_usd: float,
    daily_prices_30d: Sequence[float],
    daily_returns_90d: Sequence[float],
    btc_returns_90d: Sequence[float],
) -> CoinFeatures:
    """Compute the three clustering features for a single coin.

    Pure function — no I/O. This is the unit-testable surface.

    Parameters
    ----------
    coin_id : str
    market_cap_usd : float
    daily_prices_30d : sequence of close-prices (one per day, last 30 days)
    daily_returns_90d : sequence of daily simple returns (last 90 days)
    btc_returns_90d : the corresponding daily returns of Bitcoin
    """
    vol = _stdev(_log_returns(daily_prices_30d))
    mc_log = math.log10(max(market_cap_usd, 1.0))
    a = np.asarray(daily_returns_90d, dtype=float)
    b = np.asarray(btc_returns_90d, dtype=float)
    corr = _pearson(a, b)
    return CoinFeatures(
        coin_id=coin_id,
        volatility_30d=vol,
        market_cap_log=mc_log,
        btc_correlation=corr,
    )


# --- Cluster labelling ----------------------------------------------------


def label_clusters(centroids: np.ndarray) -> dict[int, str]:
    """Assign human-readable labels to KMeans cluster ids.

    ``centroids`` is the (n_clusters, n_features) matrix of K-Means
    centroids in standardised feature space. Column order:
    [volatility, market_cap_log, btc_correlation].

    Rules (in order):
      1. lowest volatility centroid → "stablecoins"
      2. among the rest, highest volatility AND below-median market
         cap centroid → "high_risk"
      3. of the two remaining, the one with the higher market cap →
         "blue_chip"; the other → "mid_cap"

    Falls back to deterministic ordering by cluster id if any tie.
    """
    if centroids.shape[0] != N_CLUSTERS:
        raise ValueError(f"expected {N_CLUSTERS} centroids, got {centroids.shape[0]}")
    if centroids.shape[1] < 2:
        raise ValueError("centroids must have at least 2 features")

    vol_col = centroids[:, 0]
    mc_col = centroids[:, 1]

    remaining = list(range(N_CLUSTERS))
    labels: dict[int, str] = {}

    # 1. stablecoins
    stable_idx = int(np.argmin(vol_col))
    labels[stable_idx] = "stablecoins"
    remaining.remove(stable_idx)

    # 2. high_risk among the rest
    rest_vol = {i: vol_col[i] for i in remaining}
    rest_mc = {i: mc_col[i] for i in remaining}
    median_mc = float(np.median(list(rest_mc.values())))

    high_candidates = [
        i for i in remaining if rest_mc[i] <= median_mc
    ] or remaining[:]
    high_idx = max(high_candidates, key=lambda i: rest_vol[i])
    labels[high_idx] = "high_risk"
    remaining.remove(high_idx)

    # 3. blue_chip = of the remaining two, higher market cap
    if len(remaining) == 2:
        a, b = remaining
        if mc_col[a] >= mc_col[b]:
            labels[a] = "blue_chip"
            labels[b] = "mid_cap"
        else:
            labels[a] = "mid_cap"
            labels[b] = "blue_chip"
    else:
        # Defensive: fewer than 4 distinct clusters — just enumerate.
        for i in remaining:
            labels[i] = "mid_cap"

    return labels


# --- Orchestration --------------------------------------------------------


async def _fetch_with_backoff(coro_factory):
    """Wrap a CoinGecko call with exponential-backoff for 429."""
    delays = list(RATE_LIMIT_BACKOFF)
    while True:
        try:
            return await coro_factory()
        except CoinGeckoRateLimited:
            if not delays:
                raise
            wait = delays.pop(0)
            logger.warning("clustering.rate_limited", wait_s=wait)
            await asyncio.sleep(wait)


async def _gather_features(
    cg, coins: list[dict]
) -> list[CoinFeatures]:
    """Pull 90-day price series for each coin (sequentially, with delay)
    and compute clustering features. Skips coins with bad data."""

    # Bitcoin daily-returns reference series (90d).
    btc_chart = await _fetch_with_backoff(
        lambda: cg.get_market_chart(coin_id="bitcoin", days=90, vs_currency="usd")
    )
    btc_prices = [float(p[1]) for p in (btc_chart.get("prices") or []) if p and len(p) >= 2]
    btc_returns = _log_returns(btc_prices)
    await asyncio.sleep(REQUEST_DELAY_SECONDS)

    out: list[CoinFeatures] = []
    for c in coins:
        coin_id = c.get("id")
        market_cap = float(c.get("market_cap") or 0.0)
        if not coin_id or market_cap <= 0:
            continue

        if coin_id == "bitcoin":
            prices = btc_prices
        else:
            try:
                chart = await _fetch_with_backoff(
                    lambda cid=coin_id: cg.get_market_chart(
                        coin_id=cid, days=90, vs_currency="usd"
                    )
                )
            except (CoinGeckoError, CoinGeckoRateLimited) as exc:
                logger.warning(
                    "clustering.coin_fetch_failed", coin=coin_id, error=str(exc)
                )
                continue
            prices = [
                float(p[1]) for p in (chart.get("prices") or []) if p and len(p) >= 2
            ]
            await asyncio.sleep(REQUEST_DELAY_SECONDS)

        if len(prices) < 31:
            # need at least 30 daily samples to compute volatility
            continue
        last30 = prices[-31:]  # 31 closes → 30 returns
        rets90 = _log_returns(prices)

        # Align corr-window length: take the last min(len(rets90), len(btc_returns))
        n = min(len(rets90), len(btc_returns))
        rets_for_corr = rets90[-n:]
        btc_for_corr = btc_returns[-n:]

        feat = get_clustering_features(
            coin_id=coin_id,
            market_cap_usd=market_cap,
            daily_prices_30d=last30,
            daily_returns_90d=rets_for_corr,
            btc_returns_90d=btc_for_corr,
        )
        out.append(feat)
    return out


def cluster_features_to_assignments(
    features: list[CoinFeatures],
) -> tuple[list[tuple[CoinFeatures, int, str]], np.ndarray]:
    """Standardise features, run K-Means, label clusters.

    Returns (assignments, centroids) where assignments is a list of
    (feature, cluster_id, cluster_label) tuples and centroids is the
    (n_clusters, n_features) centroid matrix in standardised space.

    Pure (no I/O) — used both by run_clustering and by tests.
    """
    if len(features) < N_CLUSTERS:
        raise ValueError(
            f"need at least {N_CLUSTERS} coins to cluster, got {len(features)}"
        )

    X = np.array(
        [[f.volatility_30d, f.market_cap_log, f.btc_correlation] for f in features],
        dtype=float,
    )
    scaler = StandardScaler()
    Xs = scaler.fit_transform(X)
    km = KMeans(n_clusters=N_CLUSTERS, random_state=RANDOM_STATE, n_init=10)
    cluster_ids = km.fit_predict(Xs)
    labels_by_cid = label_clusters(km.cluster_centers_)
    assignments = [
        (features[i], int(cluster_ids[i]), labels_by_cid[int(cluster_ids[i])])
        for i in range(len(features))
    ]
    return assignments, km.cluster_centers_


async def run_clustering(top_n: int = DEFAULT_TOP_N) -> int:
    """Refresh the AssetCluster table for the top-N coins. Returns count saved.

    Falls back to ``MIN_VIABLE_TOP_N`` (30) automatically when CoinGecko
    rate-limits us heavily. Logs the final ``top_n`` used.
    """
    cg = get_coingecko()

    try:
        markets = await _fetch_with_backoff(
            lambda: cg.list_coins_markets(
                vs_currency="usd", per_page=top_n, page=1, price_change_percentage=""
            )
        )
    except CoinGeckoRateLimited:
        if top_n > MIN_VIABLE_TOP_N:
            logger.warning("clustering.degrade_top_n", new_top_n=MIN_VIABLE_TOP_N)
            return await run_clustering(top_n=MIN_VIABLE_TOP_N)
        raise

    if len(markets) < N_CLUSTERS:
        logger.warning("clustering.too_few_coins", got=len(markets))
        return 0

    started = time.time()
    features = await _gather_features(cg, markets)
    if len(features) < N_CLUSTERS:
        logger.warning(
            "clustering.too_few_features",
            got=len(features),
            attempted=len(markets),
        )
        return 0

    assignments, _ = cluster_features_to_assignments(features)

    now = datetime.now(timezone.utc)
    saved = 0
    async with AsyncSessionLocal() as db:
        # Replace the whole table — keep it simple and consistent.
        await db.execute(delete(AssetCluster))
        for feat, cid, label in assignments:
            db.add(
                AssetCluster(
                    coin_id=feat.coin_id,
                    cluster_id=cid,
                    cluster_label=label,
                    volatility_30d=feat.volatility_30d,
                    market_cap_log=feat.market_cap_log,
                    btc_correlation=feat.btc_correlation,
                    updated_at_run=now,
                )
            )
            saved += 1
        await db.commit()

    elapsed = time.time() - started
    logger.info(
        "clustering.completed",
        coins=saved,
        elapsed_s=round(elapsed, 1),
    )
    return saved


async def list_clusters(db: AsyncSession) -> list[AssetCluster]:
    from sqlalchemy import select
    result = await db.scalars(
        select(AssetCluster).order_by(
            AssetCluster.cluster_label, AssetCluster.market_cap_log.desc()
        )
    )
    return list(result.all())


async def get_cluster_for_coin(
    db: AsyncSession, coin_id: str
) -> AssetCluster | None:
    return await db.get(AssetCluster, coin_id)


async def is_cluster_table_empty(db: AsyncSession) -> bool:
    from sqlalchemy import select, func
    cnt = await db.scalar(select(func.count(AssetCluster.coin_id)))
    return (cnt or 0) == 0
