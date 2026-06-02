"""Market-data endpoints (MOEX ISS proxy with Redis cache)."""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.deps import get_current_user
from app.integrations.moex import MoexError, MoexRateLimited, get_moex
from app.models.user import User
from app.schemas.market import (
    PriceCandle,
    PriceHistory,
    SecurityDetail,
    SecuritySearchResult,
    SecuritySummary,
)

router = APIRouter(prefix="/market", tags=["market"])


def _upstream_error(exc: Exception) -> HTTPException:
    if isinstance(exc, MoexRateLimited):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "MOEX ISS rate-limiting the request. Please try again in a "
                "moment."
            ),
        )
    return HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail=f"Market data provider error: {exc}",
    )


@router.get("/securities", response_model=list[SecuritySummary])
async def list_top_securities(
    limit: int = Query(100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
) -> list[SecuritySummary]:
    """Top MOEX shares (TQBR board) by traded value today, with last price."""
    cli = get_moex()
    try:
        data = await cli.list_top_securities(limit=limit)
    except MoexError as exc:
        raise _upstream_error(exc)
    return [SecuritySummary(**row) for row in data]


@router.get("/search", response_model=list[SecuritySearchResult])
async def search_securities(
    query: str = Query(..., min_length=1, max_length=64),
    current_user: User = Depends(get_current_user),
) -> list[SecuritySearchResult]:
    cli = get_moex()
    try:
        data = await cli.search_securities(query)
    except MoexError as exc:
        raise _upstream_error(exc)
    return [SecuritySearchResult(**row) for row in data]


@router.get("/securities/{ticker}", response_model=SecurityDetail)
async def get_security(
    ticker: str,
    current_user: User = Depends(get_current_user),
) -> SecurityDetail:
    cli = get_moex()
    try:
        snap = await cli.get_security(ticker)
    except MoexRateLimited as exc:
        raise _upstream_error(exc)
    except MoexError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        )
    if snap is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Security {ticker!r} not found on TQBR board",
        )
    return SecurityDetail(**snap)


@router.get("/securities/{ticker}/history", response_model=PriceHistory)
async def get_history(
    ticker: str,
    days: int = Query(180, ge=1, le=1825),
    current_user: User = Depends(get_current_user),
) -> PriceHistory:
    cli = get_moex()
    try:
        candles = await cli.get_history_candles(ticker, days=days)
    except MoexRateLimited as exc:
        raise _upstream_error(exc)
    except MoexError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        )
    return PriceHistory(
        ticker=ticker.upper(),
        currency="RUB",
        days=days,
        candles=[PriceCandle(**c) for c in candles],
    )
