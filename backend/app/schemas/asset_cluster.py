"""Pydantic schemas for asset-cluster endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AssetClusterRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    coin_id: str
    cluster_id: int
    cluster_label: str
    volatility_30d: float
    market_cap_log: float
    btc_correlation: float
    updated_at_run: datetime


class ClusterListResponse(BaseModel):
    items: list[AssetClusterRead]
    total: int
