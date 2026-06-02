"""Portfolio and transaction endpoints."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.portfolio import (
    PortfolioCreate,
    PortfolioRead,
    PortfolioSummary,
    PortfolioUpdate,
    TransactionCreate,
    TransactionRead,
)
from app.schemas.recommendation import (
    ActionItemRead,
    HoldingTargetRead,
    RecommendationResponse,
)
from app.services import portfolio_recommendation, portfolio_service

router = APIRouter(prefix="/portfolios", tags=["portfolios"])


@router.get("", response_model=list[PortfolioRead])
async def list_portfolios(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await portfolio_service.list_portfolios(db, current_user)


@router.post("", response_model=PortfolioRead, status_code=status.HTTP_201_CREATED)
async def create_portfolio(
    payload: PortfolioCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await portfolio_service.create_portfolio(db, current_user, payload)


@router.get("/{portfolio_id}", response_model=PortfolioRead)
async def get_portfolio(
    portfolio_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await portfolio_service.get_portfolio(db, current_user, portfolio_id)


@router.patch("/{portfolio_id}", response_model=PortfolioRead)
async def update_portfolio(
    portfolio_id: int,
    payload: PortfolioUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await portfolio_service.update_portfolio(db, current_user, portfolio_id, payload)


@router.delete("/{portfolio_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_portfolio(
    portfolio_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await portfolio_service.delete_portfolio(db, current_user, portfolio_id)


@router.get("/{portfolio_id}/summary", response_model=PortfolioSummary)
async def get_summary(
    portfolio_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await portfolio_service.build_summary(db, current_user, portfolio_id)


# ---------- Transactions ----------


@router.get("/{portfolio_id}/transactions", response_model=list[TransactionRead])
async def list_transactions(
    portfolio_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await portfolio_service.list_transactions(db, current_user, portfolio_id)


@router.post(
    "/{portfolio_id}/transactions",
    response_model=TransactionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_transaction(
    portfolio_id: int,
    payload: TransactionCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await portfolio_service.create_transaction(
        db, current_user, portfolio_id, payload
    )


@router.delete(
    "/{portfolio_id}/transactions/{tx_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_transaction(
    portfolio_id: int,
    tx_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await portfolio_service.delete_transaction(db, current_user, portfolio_id, tx_id)


# --------------------- Personalised recommendation -----------------------

@router.get(
    "/{portfolio_id}/recommendation",
    response_model=RecommendationResponse,
)
async def get_recommendation(
    portfolio_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RecommendationResponse:
    """Risk-oriented target weights for this portfolio.

    Combines the user's risk profile with the annualised volatility of each
    holding (cf. thesis gl. 1.3, eq. 1.3-1.12): fᵢ = min(1, σ_p^max / σᵢ),
    w̃ᵢ = fᵢ / σᵢ, wᵢ = w̃ᵢ / Σⱼ w̃ⱼ.

    Requires the user to have completed the risk-profile questionnaire —
    returns 400 if not.
    """
    result = await portfolio_recommendation.get_recommendation(
        db, current_user, portfolio_id
    )
    return RecommendationResponse(
        profile_type=result.profile_type,
        portfolio_id=result.portfolio_id,
        portfolio_value=result.portfolio_value,
        sigma_p_max=result.sigma_p_max,
        universe_q33=result.universe_q33,
        universe_q67=result.universe_q67,
        universe_sigma_max=result.universe_sigma_max,
        holdings=[
            HoldingTargetRead(
                ticker=h.ticker,
                name=h.name,
                quantity=h.quantity,
                volatility_annualised=h.volatility_annualised,
                risk_group=h.risk_group,
                f_coef=h.f_coef,
                w_tilde=h.w_tilde,
                target_weight=h.target_weight,
                current_weight=h.current_weight,
                target_value=h.target_value,
                current_value=h.current_value,
                delta_weight=h.delta_weight,
            )
            for h in result.holdings
        ],
        actions=[
            ActionItemRead(
                ticker=a.ticker,
                name=a.name,
                action=a.action,
                shares=a.shares,
                current_price=a.current_price,
                amount_currency=a.amount_currency,
                amount_pct=a.amount_pct,
                note=a.note,
            )
            for a in result.actions
        ],
        all_holdings_exceed_admissible=result.all_holdings_exceed_admissible,
        unclassified_value=result.unclassified_value,
        unclassified_tickers=result.unclassified_tickers,
    )
