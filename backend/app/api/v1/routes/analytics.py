"""Analytics endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.analytics import PortfolioAnalytics
from app.services import analytics_service

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/portfolios/{portfolio_id}", response_model=PortfolioAnalytics)
async def portfolio_analytics(
    portfolio_id: int,
    window_days: int = Query(30, ge=7, le=365),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await analytics_service.compute_analytics(
        db, current_user, portfolio_id, window_days=window_days
    )
