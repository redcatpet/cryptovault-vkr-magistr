"""Portfolio / holding / transaction schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.portfolio import TransactionType


class PortfolioCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=512)


class PortfolioUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=512)


class PortfolioRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    description: str | None
    created_at: datetime


class HoldingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    portfolio_id: int
    coin_id: str
    symbol: str
    name: str
    quantity: float
    avg_buy_price: float
    total_cost: float


class HoldingWithMarket(HoldingRead):
    current_price: float | None = None
    market_value: float | None = None
    unrealized_pnl: float | None = None
    unrealized_pnl_percent: float | None = None
    allocation_percent: float | None = None
    image: str | None = None


class TransactionCreate(BaseModel):
    coin_id: str = Field(min_length=1, max_length=64)
    symbol: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)
    tx_type: TransactionType
    quantity: float = Field(gt=0)
    price: float = Field(ge=0)
    fee: float = Field(default=0, ge=0)
    notes: str | None = Field(default=None, max_length=512)
    executed_at: datetime


class TransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    portfolio_id: int
    coin_id: str
    symbol: str
    name: str
    tx_type: TransactionType
    quantity: float
    price: float
    fee: float
    notes: str | None
    executed_at: datetime
    created_at: datetime


class PortfolioSummary(BaseModel):
    portfolio: PortfolioRead
    total_cost: float
    market_value: float
    unrealized_pnl: float
    unrealized_pnl_percent: float
    holdings: list[HoldingWithMarket]
