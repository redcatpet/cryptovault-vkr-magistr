"""APScheduler-powered background worker for alerts, cache warmup, cleanup
and risk-group refresh."""

from __future__ import annotations

import os

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.core.config import settings
from app.core.logging import get_logger
from app.db.session import AsyncSessionLocal
from app.integrations.moex import get_moex
from app.services.alert_service import check_alerts
from app.services.risk_grouping import is_risk_group_table_empty, run_risk_grouping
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
    """Keep MOEX TQBR top-securities snapshot hot in Redis so Market /
    Watchlist pages render instantly."""
    cli = get_moex()
    try:
        await cli.list_top_securities(limit=100)
    except Exception as exc:  # pragma: no cover
        logger.debug("warmup.failed", error=str(exc))


async def _cleanup_job() -> None:
    try:
        async with AsyncSessionLocal() as db:
            removed = await purge_expired_challenges(db)
            if removed:
                logger.info("cleanup.challenges_purged", count=removed)
    except Exception as exc:  # pragma: no cover
        logger.debug("cleanup.failed", error=str(exc))


async def _risk_grouping_job() -> None:
    """Refresh the AssetRiskGroup table (volatility + Q33/Q67 classification)."""
    try:
        saved = await run_risk_grouping()
        logger.info("risk_grouping.job_done", securities=saved)
    except Exception as exc:  # pragma: no cover
        logger.warning("risk_grouping.job_failed", error=str(exc))


async def _bootstrap_risk_grouping_if_empty() -> None:
    """If the risk-groups table is empty (fresh deployment), kick off a one-off
    run shortly after startup. Subsequent runs come from the daily job."""
    try:
        async with AsyncSessionLocal() as db:
            empty = await is_risk_group_table_empty(db)
        if empty:
            logger.info("risk_grouping.bootstrap_started")
            await _risk_grouping_job()
    except Exception as exc:  # pragma: no cover
        logger.warning("risk_grouping.bootstrap_failed", error=str(exc))


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        return
    worker_idx = os.getenv("WORKER_INDEX")
    if worker_idx is not None and worker_idx != "0":
        logger.info("scheduler.skipped_non_leader", index=worker_idx)
        return

    import datetime as _dt
    scheduler = AsyncIOScheduler(timezone="UTC")
    scheduler.add_job(
        _alert_job,
        "interval",
        seconds=settings.alert_check_interval,
        id="alert-check",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        _warmup_job,
        "interval",
        seconds=settings.price_refresh_interval,
        id="market-warmup",
        max_instances=1,
        coalesce=True,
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
    # Daily risk-group refresh; first run kicked off 30s after startup.
    scheduler.add_job(
        _risk_grouping_job,
        "interval",
        hours=24,
        id="risk-grouping",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        _bootstrap_risk_grouping_if_empty,
        "date",
        run_date=_dt.datetime.utcnow() + _dt.timedelta(seconds=30),
        id="risk-grouping-bootstrap",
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
