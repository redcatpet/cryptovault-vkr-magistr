"""Watchlist service."""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.moex import MoexError, get_moex
from app.models.user import User
from app.models.watchlist import WatchlistItem
from app.schemas.watchlist import WatchlistAdd, WatchlistItemWithPrice


async def list_watchlist(db: AsyncSession, user: User) -> list[WatchlistItem]:
    result = await db.scalars(
        select(WatchlistItem)
        .where(WatchlistItem.user_id == user.id)
        .order_by(WatchlistItem.created_at.desc())
    )
    return list(result.all())


async def add_watchlist_item(
    db: AsyncSession, user: User, payload: WatchlistAdd
) -> WatchlistItem:
    item = WatchlistItem(
        user_id=user.id,
        ticker=payload.ticker.upper(),
        name=payload.name,
    )
    db.add(item)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Security already in watchlist"
        )
    await db.refresh(item)
    return item


async def remove_watchlist_item(db: AsyncSession, user: User, item_id: int) -> None:
    item = await db.get(WatchlistItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist item not found"
        )
    await db.delete(item)
    await db.commit()


async def list_watchlist_with_prices(
    db: AsyncSession, user: User
) -> list[WatchlistItemWithPrice]:
    items = await list_watchlist(db, user)
    if not items:
        return []
    tickers = [i.ticker for i in items]
    cli = get_moex()
    try:
        top = await cli.list_top_securities(limit=500)
    except MoexError:
        top = []
    by_ticker = {r["ticker"]: r for r in top}

    out: list[WatchlistItemWithPrice] = []
    for item in items:
        info = by_ticker.get(item.ticker) or {}
        last = info.get("price")
        prev = info.get("prev_price")
        change_pct = None
        if last is not None and prev:
            change_pct = (last - prev) / prev * 100
        out.append(
            WatchlistItemWithPrice(
                id=item.id,
                user_id=item.user_id,
                ticker=item.ticker,
                name=item.name,
                created_at=item.created_at,
                current_price=last,
                price_change_percentage_24h=change_pct,
            )
        )
    return out
