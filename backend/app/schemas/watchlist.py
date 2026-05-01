"""Watchlist schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class WatchlistAdd(BaseModel):
    coin_id: str = Field(min_length=1, max_length=64)
    symbol: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)


class WatchlistItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    coin_id: str
    symbol: str
    name: str
    created_at: datetime


class WatchlistItemWithPrice(WatchlistItemRead):
    current_price: float | None = None
    price_change_percentage_24h: float | None = None
    image: str | None = None
