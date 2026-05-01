"""Alert service: CRUD and background checking logic."""

from __future__ import annotations

from datetime import datetime, timezone
from itertools import islice
from typing import Iterable, Iterator, TypeVar

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.metrics import alert_worker_run_duration, alerts_triggered
from app.integrations.coingecko import get_coingecko
from app.models.alert import Alert, AlertCondition, AlertStatus
from app.models.user import User
from app.schemas.alert import AlertCreate, AlertUpdate

logger = get_logger(__name__)

T = TypeVar("T")

# CoinGecko's /simple/price has a URL length limit (~8KB). To stay well clear we
# chunk large alert sets into batches of this many coin IDs per HTTP call.
_PRICE_BATCH_SIZE = 80


def _chunked(seq: Iterable[T], size: int) -> Iterator[list[T]]:
    it = iter(seq)
    while True:
        batch = list(islice(it, size))
        if not batch:
            return
        yield batch


async def list_alerts(db: AsyncSession, user: User) -> list[Alert]:
    result = await db.scalars(
        select(Alert).where(Alert.user_id == user.id).order_by(Alert.created_at.desc())
    )
    return list(result.all())


async def create_alert(db: AsyncSession, user: User, payload: AlertCreate) -> Alert:
    alert = Alert(
        user_id=user.id,
        coin_id=payload.coin_id,
        symbol=payload.symbol.upper(),
        name=payload.name,
        condition=payload.condition,
        threshold_price=payload.threshold_price,
        threshold_currency=(payload.threshold_currency or "usd").lower(),
    )
    db.add(alert)
    await db.commit()
    await db.refresh(alert)
    return alert


async def _get_owned(db: AsyncSession, user: User, alert_id: int) -> Alert:
    alert = await db.get(Alert, alert_id)
    if not alert or alert.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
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

    Groups alerts by `threshold_currency` so a RUB-denominated threshold is
    compared against RUB price, not USD. Batches CoinGecko requests to stay
    well below URL-length limits.

    Returns the number of alerts newly triggered.
    """
    result = await db.scalars(select(Alert).where(Alert.status == AlertStatus.ACTIVE))
    alerts = list(result.all())
    if not alerts:
        return 0

    # group alerts by currency to minimise cross-currency confusion
    by_currency: dict[str, list[Alert]] = {}
    for a in alerts:
        by_currency.setdefault((a.threshold_currency or "usd").lower(), []).append(a)

    cg = get_coingecko()
    # map: (currency, coin_id) -> price
    price_map: dict[tuple[str, str], float] = {}
    for ccy, group in by_currency.items():
        coin_ids = sorted({a.coin_id for a in group})
        for chunk in _chunked(coin_ids, _PRICE_BATCH_SIZE):
            try:
                prices = await cg.get_simple_price(chunk, vs_currencies=ccy)
            except Exception as exc:
                logger.warning("alerts.price_fetch_failed", currency=ccy, error=str(exc))
                continue
            for coin_id, currencies in prices.items():
                val = (currencies or {}).get(ccy)
                if val is not None:
                    price_map[(ccy, coin_id)] = float(val)

    triggered = 0
    now = datetime.now(timezone.utc)
    for alert in alerts:
        ccy = (alert.threshold_currency or "usd").lower()
        current = price_map.get((ccy, alert.coin_id))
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
