"""Risk-group endpoints — read-only views over the asset_risk_groups table.

The table is populated by the daily background scheduler (volatility +
Q33/Q67 classification across IMOEX constituents). Endpoints are
authenticated to keep usage attributable, but the data itself is global
(not per-user).
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.asset_risk_group import (
    AssetRiskGroupRead,
    RiskGroupListResponse,
)
from app.services import risk_grouping

router = APIRouter(prefix="/risk-groups", tags=["risk-groups"])


@router.get("", response_model=RiskGroupListResponse)
async def list_risk_groups(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RiskGroupListResponse:
    items = await risk_grouping.list_risk_groups(db)
    quantiles = await risk_grouping.get_universe_quantiles(db)
    q33, q67, sigma_max = quantiles if quantiles else (None, None, None)
    return RiskGroupListResponse(
        items=[AssetRiskGroupRead.model_validate(it) for it in items],
        total=len(items),
        q33=q33,
        q67=q67,
        sigma_max=sigma_max,
    )


@router.get("/{ticker}", response_model=AssetRiskGroupRead)
async def get_risk_group_for_ticker(
    ticker: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AssetRiskGroupRead:
    row = await risk_grouping.get_risk_group_for(db, ticker)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No risk-group assignment for ticker={ticker!r}",
        )
    return AssetRiskGroupRead.model_validate(row)
