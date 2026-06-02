"""Market-data schemas (MOEX securities)."""

from datetime import date

from pydantic import BaseModel, ConfigDict


class SecuritySummary(BaseModel):
    """Compact entry for list endpoints (Market, search, watchlist)."""
    model_config = ConfigDict(extra="ignore")

    ticker: str                      # SECID (e.g. "SBER")
    short_name: str | None = None    # short Cyrillic name
    name: str | None = None          # full name (where available)
    latin_name: str | None = None
    isin: str | None = None
    price: float | None = None       # last traded, RUB
    prev_price: float | None = None  # previous close, RUB
    lot_size: int | None = None
    currency: str = "RUB"
    value_today: float | None = None
    volume_today: int | None = None
    updated_at: str | None = None


class SecurityDetail(BaseModel):
    """Detailed snapshot for one security."""
    model_config = ConfigDict(extra="ignore")

    ticker: str
    short_name: str | None = None
    latin_name: str | None = None
    full_name: str | None = None
    isin: str | None = None
    lot_size: int | None = None
    currency: str = "RUB"
    price: float | None = None
    prev_price: float | None = None
    prev_date: str | None = None
    open: float | None = None
    low: float | None = None
    high: float | None = None
    value_today: float | None = None
    volume_today: int | None = None
    updated_at: str | None = None


class PriceCandle(BaseModel):
    date: date | str
    open: float | None = None
    low: float | None = None
    high: float | None = None
    close: float
    volume: int | None = None


class PriceHistory(BaseModel):
    ticker: str
    currency: str = "RUB"
    days: int
    candles: list[PriceCandle]


class SecuritySearchResult(BaseModel):
    ticker: str
    short_name: str | None = None
    name: str | None = None
