"""Alert schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.alert import AlertCondition, AlertStatus


class AlertCreate(BaseModel):
    coin_id: str = Field(min_length=1, max_length=64)
    symbol: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)
    condition: AlertCondition
    threshold_price: float = Field(gt=0)
    threshold_currency: str = Field(default="usd", min_length=2, max_length=8)


class AlertUpdate(BaseModel):
    threshold_price: float | None = Field(default=None, gt=0)
    threshold_currency: str | None = Field(default=None, min_length=2, max_length=8)
    condition: AlertCondition | None = None
    status: AlertStatus | None = None


class AlertRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    coin_id: str
    symbol: str
    name: str
    condition: AlertCondition
    threshold_price: float
    threshold_currency: str
    status: AlertStatus
    notified: bool
    triggered_at: datetime | None
    triggered_price: float | None
    created_at: datetime
