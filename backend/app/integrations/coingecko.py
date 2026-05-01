"""CoinGecko API client with Redis caching.

The free CoinGecko tier allows ~30 requests per minute, so we aggressively
cache all responses in Redis with the configured TTL (default 60 s).

All endpoints are read-only — no user data is ever transmitted.

Rate-limit strategy (429):
  * We DO NOT retry on 429 — retrying from the same IP just prolongs the ban.
  * Instead, when we hit 429 and have a stale cache, we serve the stale value
    and extend its TTL slightly so the next read doesn't immediately miss
    again ("negative cache" pattern).
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.core.config import settings
from app.core.logging import get_logger
from app.core.metrics import (
    coingecko_cache,
    coingecko_request_duration,
    coingecko_requests,
)
from app.db.redis import get_redis

logger = get_logger(__name__)


class CoinGeckoError(Exception):
    """Raised when CoinGecko returns a non-retryable error."""


class CoinGeckoRateLimited(CoinGeckoError):
    """Raised when CoinGecko returns 429."""


class CoinGeckoClient:
    """Async wrapper around the public CoinGecko REST API."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: float | None = None,
    ) -> None:
        self.base_url = (base_url or settings.coingecko_base_url).rstrip("/")
        self.api_key = api_key if api_key is not None else settings.coingecko_api_key
        self.timeout = timeout or settings.coingecko_timeout
        self.cache_ttl = settings.coingecko_cache_ttl
        # Per-key in-process locks to prevent cache-stampede: if 100 concurrent
        # requests all miss the same key, only one hits upstream — the rest
        # wait for the cache to be populated and then read from it.
        self._locks: dict[str, asyncio.Lock] = {}

    # ------------------------------------------------------------------ helpers

    def _cache_key(self, path: str, params: dict[str, Any] | None) -> str:
        suffix = ""
        if params:
            parts = sorted(params.items())
            suffix = ":" + "&".join(f"{k}={v}" for k, v in parts)
        return f"coingecko:{path}{suffix}"

    def _get_lock(self, key: str) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
        return lock

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5, min=0.5, max=4),
        # Retry only on transient network errors and 5xx; never on 429.
        retry=retry_if_exception_type(
            (httpx.TimeoutException, httpx.ConnectError, httpx.ReadError)
        ),
    )
    async def _fetch(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"{self.base_url}{path}"
        headers: dict[str, str] = {"accept": "application/json"}
        if self.api_key:
            headers["x-cg-demo-api-key"] = self.api_key
        start = time.perf_counter()
        status_label = "error"
        try:
            async with httpx.AsyncClient(timeout=self.timeout, headers=headers) as client:
                response = await client.get(url, params=params)
                if response.status_code == 429:
                    status_label = "429"
                    logger.warning("coingecko.rate_limited", url=url)
                    raise CoinGeckoRateLimited("CoinGecko rate-limited the request")
                if 500 <= response.status_code < 600:
                    status_label = "5xx"
                    raise httpx.ReadError(
                        f"server error {response.status_code}",
                        request=response.request,
                    )
                if response.status_code >= 400:
                    status_label = "4xx"
                    raise CoinGeckoError(
                        f"CoinGecko {response.status_code}: {response.text[:200]}"
                    )
                status_label = "ok"
                return response.json()
        finally:
            coingecko_requests.labels(endpoint=path, status=status_label).inc()
            coingecko_request_duration.labels(endpoint=path).observe(
                time.perf_counter() - start
            )

    async def _get_cached(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        ttl: int | None = None,
    ) -> Any:
        cache_key = self._cache_key(path, params)
        redis = get_redis()

        # Try cache first.
        try:
            cached = await redis.get(cache_key)
        except Exception as exc:  # pragma: no cover
            logger.warning("redis.get_failed", key=cache_key, error=str(exc))
            cached = None
        if cached:
            coingecko_cache.labels(outcome="hit").inc()
            return json.loads(cached)

        # Stampede guard: first miss fetches; concurrent misses wait.
        lock = self._get_lock(cache_key)
        async with lock:
            # Re-check cache after acquiring the lock.
            try:
                cached = await redis.get(cache_key)
            except Exception:  # pragma: no cover
                cached = None
            if cached:
                coingecko_cache.labels(outcome="hit").inc()
                return json.loads(cached)

            coingecko_cache.labels(outcome="miss").inc()
            try:
                data = await self._fetch(path, params)
            except CoinGeckoRateLimited:
                # Serve a stale copy if we have one; otherwise re-raise.
                stale_key = cache_key + ":stale"
                try:
                    stale = await redis.get(stale_key)
                except Exception:  # pragma: no cover
                    stale = None
                if stale:
                    coingecko_cache.labels(outcome="stale").inc()
                    logger.info("coingecko.stale_served", key=cache_key)
                    return json.loads(stale)
                raise

            payload = json.dumps(data)
            try:
                await redis.set(cache_key, payload, ex=ttl or self.cache_ttl)
                # Keep a separate long-lived copy so we have something to serve
                # on the next 429 even if the fresh TTL has lapsed.
                await redis.set(cache_key + ":stale", payload, ex=(ttl or self.cache_ttl) * 10)
            except Exception as exc:  # pragma: no cover
                logger.warning("redis.set_failed", key=cache_key, error=str(exc))
            return data

    # ------------------------------------------------------------------ public API

    async def ping(self) -> bool:
        data = await self._fetch("/ping")
        return bool(data)

    async def list_coins_markets(
        self,
        vs_currency: str = "usd",
        per_page: int = 100,
        page: int = 1,
        ids: list[str] | None = None,
        price_change_percentage: str = "24h,7d",
        order: str = "market_cap_desc",
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "vs_currency": vs_currency,
            "order": order,
            "per_page": min(per_page, 250),
            "page": page,
            "sparkline": "false",
            "price_change_percentage": price_change_percentage,
        }
        if ids:
            params["ids"] = ",".join(ids)
        data = await self._get_cached("/coins/markets", params)
        return list(data or [])

    async def get_simple_price(
        self,
        coin_ids: list[str],
        vs_currencies: str = "usd",
    ) -> dict[str, dict[str, float]]:
        if not coin_ids:
            return {}
        params = {
            "ids": ",".join(sorted(set(coin_ids))),
            "vs_currencies": vs_currencies,
        }
        data = await self._get_cached("/simple/price", params)
        return dict(data or {})

    async def get_coin_detail(self, coin_id: str) -> dict[str, Any]:
        params = {
            "localization": "false",
            "tickers": "false",
            "market_data": "true",
            "community_data": "false",
            "developer_data": "false",
            "sparkline": "false",
        }
        data = await self._get_cached(
            f"/coins/{coin_id}", params, ttl=self.cache_ttl * 5
        )
        return dict(data or {})

    async def get_market_chart(
        self,
        coin_id: str,
        days: int = 30,
        vs_currency: str = "usd",
    ) -> dict[str, Any]:
        params = {
            "vs_currency": vs_currency,
            "days": str(days),
        }
        # Historical data changes less frequently the longer the window is —
        # cache proportionally longer so repeated views are instant.
        # base TTL is 60 s; these multipliers give 1m / 5m / 10m / 30m.
        if days <= 1:
            ttl = self.cache_ttl          # 60 s
        elif days <= 7:
            ttl = self.cache_ttl * 5      # 5 min
        elif days <= 30:
            ttl = self.cache_ttl * 10     # 10 min
        else:
            ttl = self.cache_ttl * 30     # 30 min for 90d / 1y
        data = await self._get_cached(
            f"/coins/{coin_id}/market_chart", params, ttl=ttl
        )
        return dict(data or {})

    async def search(self, query: str) -> dict[str, Any]:
        data = await self._get_cached(
            "/search",
            {"query": query},
            ttl=self.cache_ttl * 5,
        )
        return dict(data or {})


_client: CoinGeckoClient | None = None


def get_coingecko() -> CoinGeckoClient:
    global _client
    if _client is None:
        _client = CoinGeckoClient()
    return _client
