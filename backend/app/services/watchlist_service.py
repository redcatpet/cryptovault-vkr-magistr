"""Watchlist service."""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.coingecko import get_coingecko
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
        coin_id=payload.coin_id,
        symbol=payload.symbol.upper(),
        name=payload.name,
    )
    db.add(item)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Coin already in watchlist")
    await db.refresh(item)
    return item


async def remove_watchlist_item(db: AsyncSession, user: User, item_id: int) -> None:
    item = await db.get(WatchlistItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist item not found")
    await db.delete(item)
    await db.commit()


async def list_watchlist_with_prices(
    db: AsyncSession, user: User
) -> list[WatchlistItemWithPrice]:
    items = await list_watchlist(db, user)
    if not items:
        return []
    coin_ids = [i.coin_id for i in items]
    cg = get_coingecko()
    try:
        markets = await cg.list_coins_markets(
            vs_currency=(user.display_currency or "usd").lower(),
            per_page=len(coin_ids),
            ids=coin_ids,
            price_change_percentage="24h",
        )
    except Exception:
        # External API unavailable (rate-limited / network) — degrade gracefully.
        markets = []
    index = {m["id"]: m for m in markets}

    out: list[WatchlistItemWithPrice] = []
    for item in items:
        info = index.get(item.coin_id) or {}
        out.append(
            WatchlistItemWithPrice(
                id=item.id,
                user_id=item.user_id,
                coin_id=item.coin_id,
                symbol=item.symbol,
                name=item.name,
                created_at=item.created_at,
                current_price=info.get("current_price"),
                price_change_percentage_24h=info.get("price_change_percentage_24h"),
                image=info.get("image"),
            )
        )
    return out
