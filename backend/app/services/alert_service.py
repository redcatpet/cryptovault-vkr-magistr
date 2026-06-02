"""Alert service: CRUD and background checking logic.

Prices come from MOEX (TQBR board, RUB). Thresholds are always RUB.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.metrics import alert_worker_run_duration, alerts_triggered
from app.integrations.moex import MoexError, get_moex
from app.models.alert import Alert, AlertCondition, AlertStatus
from app.models.user import User
from app.schemas.alert import AlertCreate, AlertUpdate

logger = get_logger(__name__)


async def list_alerts(db: AsyncSession, user: User) -> list[Alert]:
    result = await db.scalars(
        select(Alert).where(Alert.user_id == user.id).order_by(Alert.created_at.desc())
    )
    return list(result.all())


async def create_alert(db: AsyncSession, user: User, payload: AlertCreate) -> Alert:
    alert = Alert(
        user_id=user.id,
        ticker=payload.ticker.upper(),
        name=payload.name,
        condition=payload.condition,
        threshold_price=payload.threshold_price,
    )
    db.add(alert)
    await db.commit()
    await db.refresh(alert)
    return alert


async def _get_owned(db: AsyncSession, user: User, alert_id: int) -> Alert:
    alert = await db.get(Alert, alert_id)
    if not alert or alert.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found"
        )
    return alert


async def update_alert(
    db: AsyncSession, user: User, alert_id: int, payload: AlertUpdate
) -> Alert:
    alert = await _get_owned(db, user, alert_id)
    if payload.threshold_price is not None:
        alert.threshold_price = payload.threshold_price
    if payload.condition is not None:
        alert.condition = payload.condition
    if payload.status is not None:
        alert.status = payload.status
        if payload.status == AlertStatus.ACTIVE:
            alert.notified = False
            alert.triggered_at = None
            alert.triggered_price = None
    await db.commit()
    await db.refresh(alert)
    return alert


async def delete_alert(db: AsyncSession, user: User, alert_id: int) -> None:
    alert = await _get_owned(db, user, alert_id)
    await db.delete(alert)
    await db.commit()


async def list_pending_notifications(db: AsyncSession, user: User) -> list[Alert]:
    result = await db.scalars(
        select(Alert).where(
            Alert.user_id == user.id,
            Alert.status == AlertStatus.TRIGGERED,
            Alert.notified.is_(False),
        )
    )
    return list(result.all())


async def acknowledge_notification(db: AsyncSession, user: User, alert_id: int) -> Alert:
    alert = await _get_owned(db, user, alert_id)
    alert.notified = True
    await db.commit()
    await db.refresh(alert)
    return alert


@alert_worker_run_duration.time()
async def check_alerts(db: AsyncSession) -> int:
    """Poll current prices and trigger any matching alerts.

    All MOEX prices are RUB; thresholds are stored as RUB. Returns the
    number of alerts newly triggered.
    """
    result = await db.scalars(select(Alert).where(Alert.status == AlertStatus.ACTIVE))
    alerts = list(result.all())
    if not alerts:
        return 0

    tickers = sorted({a.ticker for a in alerts})
    cli = get_moex()
    try:
        price_map = await cli.get_quotes(tickers)
    except MoexError as exc:
        logger.warning("alerts.price_fetch_failed", error=str(exc))
        return 0

    triggered = 0
    now = datetime.now(timezone.utc)
    for alert in alerts:
        current = price_map.get(alert.ticker)
        if current is None:
            continue
        threshold = float(alert.threshold_price)
        fires = (
            (alert.condition == AlertCondition.ABOVE and current >= threshold)
            or (alert.condition == AlertCondition.BELOW and current <= threshold)
        )
        if fires:
            alert.status = AlertStatus.TRIGGERED
            alert.triggered_at = now
            alert.triggered_price = current
            triggered += 1
            alerts_triggered.inc()
    if triggered:
        await db.commit()
    return triggered
