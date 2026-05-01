"""Pydantic schemas for the portfolio-recommendation endpoint."""

from pydantic import BaseModel

from app.models.risk_profile import RiskProfileType


class ClusterAllocationRead(BaseModel):
    label: str
    weight: float
    market_value: float


class ClusterDeviationRead(BaseModel):
    label: str
    target: float
    current: float
    delta: float


class ActionItemRead(BaseModel):
    cluster_label: str
    action: str
    amount_currency: float
    amount_pct: float
    note: str


class RecommendationResponse(BaseModel):
    profile_type: RiskProfileType
    portfolio_id: int
    portfolio_value: float
    target: list[ClusterAllocationRead]
    current: list[ClusterAllocationRead]
    deviations: list[ClusterDeviationRead]
    actions: list[ActionItemRead]
    unclassified_value: float
    unclassified_coin_ids: list[str]
