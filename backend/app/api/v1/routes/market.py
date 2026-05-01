"""Market data endpoints (CoinGecko proxy with Redis cache)."""

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.deps import get_current_user
from app.integrations.coingecko import (
    CoinGeckoError,
    CoinGeckoRateLimited,
    get_coingecko,
)
from app.models.user import User
from app.schemas.market import CoinDetail, CoinSummary, PriceHistory, PriceHistoryPoint

router = APIRouter(prefix="/market", tags=["market"])

# Accepted vs_currency values — the CoinGecko "supported currencies" list is
# large, but these are the ones we surface in the UI.
_CURRENCY_RE = r"^[a-zA-Z]{2,8}$"


def _upstream_error(exc: Exception) -> HTTPException:
    if isinstance(exc, CoinGeckoRateLimited):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Market data provider is rate-limiting the request. Please try again in a moment.",
        )
    return HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail=f"Market data provider error: {exc}",
    )


@router.get("/coins", response_model=list[CoinSummary])
async def list_top_coins(
    vs_currency: str = Query("usd", pattern=_CURRENCY_RE),
    per_page: int = Query(50, ge=1, le=250),
    page: int = Query(1, ge=1),
    current_user: User = Depends(get_current_user),
) -> list[CoinSummary]:
    cg = get_coingecko()
    try:
        data = await cg.list_coins_markets(
            vs_currency=vs_currency,
            per_page=per_page,
            page=page,
        )
    except (CoinGeckoError, httpx.HTTPError) as exc:
        raise _upstream_error(exc)
    return [CoinSummary(**row) for row in data]


@router.get("/search")
async def search_coins(
    query: str = Query(..., min_length=1, max_length=64),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    cg = get_coingecko()
    try:
        data = await cg.search(query)
    except (CoinGeckoError, httpx.HTTPError) as exc:
        raise _upstream_error(exc)
    return data.get("coins") or []


@router.get("/coins/{coin_id}", response_model=CoinDetail)
async def get_coin(
    coin_id: str,
    vs_currency: str = Query("usd", pattern=_CURRENCY_RE),
    current_user: User = Depends(get_current_user),
) -> CoinDetail:
    cg = get_coingecko()
    try:
        data = await cg.get_coin_detail(coin_id)
    except CoinGeckoRateLimited as exc:
        raise _upstream_error(exc)
    except CoinGeckoError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except httpx.HTTPError as exc:
        raise _upstream_error(exc)

    market = data.get("market_data") or {}
    desc = (data.get("description") or {}).get("en")
    image = (data.get("image") or {}).get("large")
    homepage_list = (data.get("links") or {}).get("homepage") or []
    homepage = next((h for h in homepage_list if h), None)

    ccy = vs_currency.lower()

    def price(field: str) -> float | None:
        """Read a per-currency value from `market_data[field][ccy]`. CoinGecko
        formats these as dicts keyed by lowercase currency code. Falls back to
        USD if the requested currency isn't available."""
        bucket = market.get(field)
        if not isinstance(bucket, dict):
            # Some fields are flat scalars (e.g. `market_cap_rank`) — don't treat
            # them as currency buckets.
            return float(bucket) if isinstance(bucket, (int, float)) else None
        value = bucket.get(ccy)
        if value is None:
            value = bucket.get("usd")
        return float(value) if value is not None else None

    def pct_in_currency(field: str) -> float | None:
        """Percentage changes live in `price_change_percentage_<window>_in_currency[ccy]`.
        The top-level `price_change_percentage_<window>` field in CoinGecko is
        USD-only — we prefer the currency-specific breakdown."""
        bucket = market.get(f"{field}_in_currency")
        if isinstance(bucket, dict):
            value = bucket.get(ccy)
            if value is not None:
                return float(value)
        # fall back to top-level (USD)
        value = market.get(field)
        return float(value) if isinstance(value, (int, float)) else None

    def change_abs(field: str) -> float | None:
        """Absolute change (e.g. price_change_24h). CoinGecko keeps this flat in
        USD; the currency-specific value lives under `<field>_in_currency[ccy]`."""
        bucket = market.get(f"{field}_in_currency")
        if isinstance(bucket, dict):
            value = bucket.get(ccy)
            if value is not None:
                return float(value)
        value = market.get(field)
        return float(value) if isinstance(value, (int, float)) else None

    return CoinDetail(
        id=data.get("id") or coin_id,
        symbol=(data.get("symbol") or "").upper(),
        name=data.get("name") or coin_id,
        description=desc,
        image=image,
        current_price=price("current_price"),
        market_cap=price("market_cap"),
        market_cap_rank=market.get("market_cap_rank"),
        total_volume=price("total_volume"),
        high_24h=price("high_24h"),
        low_24h=price("low_24h"),
        price_change_24h=change_abs("price_change_24h"),
        price_change_percentage_24h=pct_in_currency("price_change_percentage_24h"),
        price_change_percentage_7d=pct_in_currency("price_change_percentage_7d"),
        price_change_percentage_30d=pct_in_currency("price_change_percentage_30d"),
        circulating_supply=market.get("circulating_supply"),
        total_supply=market.get("total_supply"),
        max_supply=market.get("max_supply"),
        ath=price("ath"),
        atl=price("atl"),
        homepage=homepage,
    )


@router.get("/coins/{coin_id}/history", response_model=PriceHistory)
async def get_history(
    coin_id: str,
    days: int = Query(30, ge=1, le=365),
    vs_currency: str = Query("usd", pattern=_CURRENCY_RE),
    current_user: User = Depends(get_current_user),
) -> PriceHistory:
    cg = get_coingecko()
    try:
        data = await cg.get_market_chart(coin_id=coin_id, days=days, vs_currency=vs_currency)
    except CoinGeckoRateLimited as exc:
        raise _upstream_error(exc)
    except CoinGeckoError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except httpx.HTTPError as exc:
        raise _upstream_error(exc)
    points = [
        PriceHistoryPoint(timestamp=int(p[0]), price=float(p[1]))
        for p in (data.get("prices") or [])
        if p and len(p) >= 2
    ]
    return PriceHistory(coin_id=coin_id, currency=vs_currency, days=days, points=points)
