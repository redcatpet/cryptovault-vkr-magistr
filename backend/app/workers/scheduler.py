"""APScheduler-powered background worker for alerts, cache warmup, and cleanup."""

from __future__ import annotations

import os

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.core.config import settings
from app.core.logging import get_logger
from app.db.session import AsyncSessionLocal
from app.integrations.coingecko import get_coingecko
from app.services.alert_service import check_alerts
from app.services.asset_clustering import is_cluster_table_empty, run_clustering
from app.services.twofa_service import purge_expired_challenges

logger = get_logger(__name__)

_scheduler: AsyncIOScheduler | None = None


async def _alert_job() -> None:
    try:
        async with AsyncSessionLocal() as db:
            triggered = await check_alerts(db)
            if triggered:
                logger.info("alerts.triggered", count=triggered)
    except Exception as exc:  # pragma: no cover
        logger.warning("alerts.job_failed", error=str(exc))


async def _warmup_job() -> None:
    """Keep the most frequently-viewed CoinGecko responses hot in Redis so
    users never wait for a cold fetch. Calls are SEQUENTIAL with a small gap:
    parallel warmup bursts tend to trigger CoinGecko's burst-rate limit, so
    staggering gives each call its own slot and keeps both buckets fresh.

    Pre-warmed buckets:
      * top-50 markets in USD (shared by Dashboard and Market page 1)
      * top-50 markets in RUB (shared by Russian users' Dashboard and Market)
    """
    import asyncio as _aio

    cg = get_coingecko()
    for ccy in ("usd", "rub"):
        try:
            await cg.list_coins_markets(vs_currency=ccy, per_page=50, page=1)
        except Exception as exc:  # pragma: no cover
            logger.debug("warmup.failed", currency=ccy, error=str(exc))
        await _aio.sleep(1.2)  # small gap between upstream calls


async def _cleanup_job() -> None:
    try:
        async with AsyncSessionLocal() as db:
            removed = await purge_expired_challenges(db)
            if removed:
                logger.info("cleanup.challenges_purged", count=removed)
    except Exception as exc:  # pragma: no cover
        logger.debug("cleanup.failed", error=str(exc))


async def _clustering_job() -> None:
    """Refresh asset-cluster assignments. Runs once daily."""
    try:
        saved = await run_clustering()
        logger.info("clustering.job_done", coins=saved)
    except Exception as exc:  # pragma: no cover
        logger.warning("clustering.job_failed", error=str(exc))


async def _bootstrap_clustering_if_empty() -> None:
    """If the cluster table is empty (fresh deployment), kick off a one-off
    run shortly after startup. Subsequent runs come from the daily job."""
    try:
        async with AsyncSessionLocal() as db:
            empty = await is_cluster_table_empty(db)
        if empty:
            logger.info("clustering.bootstrap_started")
            await _clustering_job()
    except Exception as exc:  # pragma: no cover
        logger.warning("clustering.bootstrap_failed", error=str(exc))


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        return
    # Multi-worker protection: if this Python process has sibling workers (e.g.
    # `uvicorn --workers 4`), only the process with index 0 runs the scheduler.
    # Otherwise alerts fire N times per interval. WORKER_INDEX is set by the
    # user's deployment config; absent → assume single-worker.
    worker_idx = os.getenv("WORKER_INDEX")
    if worker_idx is not None and worker_idx != "0":
        logger.info("scheduler.skipped_non_leader", index=worker_idx)
        return

    scheduler = AsyncIOScheduler(timezone="UTC")
    scheduler.add_job(
        _alert_job,
        "interval",
        seconds=settings.alert_check_interval,
        id="alert-check",
        max_instances=1,
        coalesce=True,
    )
    import datetime as _dt
    # Interval job for the long-running warmup
    scheduler.add_job(
        _warmup_job,
        "interval",
        seconds=settings.price_refresh_interval,
        id="price-warmup",
        max_instances=1,
        coalesce=True,
        # Fire the first warmup ~3 seconds after startup so both currency
        # buckets are pre-populated before any user request arrives.
        next_run_time=_dt.datetime.utcnow() + _dt.timedelta(seconds=3),
    )
    scheduler.add_job(
        _cleanup_job,
        "interval",
        hours=1,
        id="cleanup",
        max_instances=1,
        coalesce=True,
    )
    # Daily clustering refresh. The very first run (when the table is
    # empty) is kicked off ~30 seconds after startup by
    # _bootstrap_clustering_if_empty so the deployment doesn't have to
    # wait 24h for its first cluster assignments.
    scheduler.add_job(
        _clustering_job,
        "interval",
        hours=24,
        id="asset-clustering",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        _bootstrap_clustering_if_empty,
        "date",
        run_date=_dt.datetime.utcnow() + _dt.timedelta(seconds=30),
        id="clustering-bootstrap",
        max_instances=1,
    )
    scheduler.start()
    _scheduler = scheduler
    logger.info("scheduler.started")


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        try:
            _scheduler.shutdown(wait=False)
        except Exception:
            pass
        _scheduler = None
        logger.info("scheduler.stopped")
