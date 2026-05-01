"""Market data schemas."""

from pydantic import BaseModel, ConfigDict


class CoinSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    symbol: str
    name: str
    image: str | None = None
    current_price: float | None = None
    market_cap: float | None = None
    market_cap_rank: int | None = None
    price_change_percentage_24h: float | None = None
    price_change_percentage_7d_in_currency: float | None = None
    total_volume: float | None = None
    circulating_supply: float | None = None


class CoinPrice(BaseModel):
    coin_id: str
    price: float
    currency: str = "usd"


class PriceHistoryPoint(BaseModel):
    timestamp: int  # milliseconds
    price: float


class PriceHistory(BaseModel):
    coin_id: str
    currency: str
    days: int
    points: list[PriceHistoryPoint]


class CoinDetail(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    symbol: str
    name: str
    description: str | None = None
    image: str | None = None
    current_price: float | None = None
    market_cap: float | None = None
    market_cap_rank: int | None = None
    total_volume: float | None = None
    high_24h: float | None = None
    low_24h: float | None = None
    price_change_24h: float | None = None
    price_change_percentage_24h: float | None = None
    price_change_percentage_7d: float | None = None
    price_change_percentage_30d: float | None = None
    circulating_supply: float | None = None
    total_supply: float | None = None
    max_supply: float | None = None
    ath: float | None = None
    atl: float | None = None
    homepage: str | None = None
