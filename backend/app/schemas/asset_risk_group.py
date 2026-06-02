"""Pydantic schemas for asset risk-group endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AssetRiskGroupRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ticker: str
    risk_group: str                # 'low' | 'mid' | 'high'
    volatility_annualised: float
    sample_size_days: int
    updated_at_run: datetime


class RiskGroupListResponse(BaseModel):
    items: list[AssetRiskGroupRead]
    total: int
    q33: float | None = None       # universe Q33 cut-off
    q67: float | None = None       # universe Q67 cut-off
    sigma_max: float | None = None # universe maximum σ
