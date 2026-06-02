"""Moscow Exchange (MOEX) ISS API client with Redis caching.

ISS — Information & Statistical Server — https://iss.moex.com/iss/

The endpoint is public and does not require an API key. All responses are
read-only market data: securities lists, candles, current prices.

ISS response shape is a JSON envelope of named blocks; each block has
``columns`` (list of field names) and ``data`` (list of rows). This module
normalises that into list[dict].

Caching: every request is keyed by the path + query and stored in Redis with
a TTL. Historical / index data is cached longer than live quotes.
"""

from __future__ import annotations

import asyncio
import json
import time
from datetime import date, timedelta
from typing import Any, Iterable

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
    market_cache,
    market_request_duration,
    market_requests,
)
from app.db.redis import get_redis

logger = get_logger(__name__)


BASE_URL = "https://iss.moex.com/iss"

# Stock-market shares on the main TQBR board (T+ settlement, RUB).
SHARES_PATH = "engines/stock/markets/shares/boards/TQBR"

# IMOEX — the headline index of Moscow Exchange (~50 most liquid blue chips).
IMOEX_INDEX = "IMOEX"


class MoexError(RuntimeError):
    """Generic upstream failure from ISS."""


class MoexRateLimited(MoexError):
    """ISS returned 429 — back off."""


def _iss_block_to_dicts(block: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Turn an ISS {columns, data} block into list[dict]."""
    if not block:
        return []
    cols = block.get("columns") or []
    rows = block.get("data") or []
    return [dict(zip(cols, row)) for row in rows]


class MoexClient:
    """Async ISS client. One instance per app, reused across requests."""

    def __init__(self) -> None:
        self._client = httpx.AsyncClient(
            base_url=BASE_URL,
            timeout=settings.moex_timeout,
            headers={
                "User-Agent": "RiskVault/0.2 (https://github.com/) Python httpx",
                "Accept": "application/json",
            },
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    # ------------------------------------------------------------------
    #  Low-level: cached GET
    # ------------------------------------------------------------------

    async def _get(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        cache_ttl: int | None = None,
    ) -> dict[str, Any]:
        params = params or {}
        # ISS always wants iss.json wrapper:
        params.setdefault("iss.meta", "off")

        cache_key = "moex:" + path + "?" + "&".join(
            f"{k}={params[k]}" for k in sorted(params)
        )
        ttl = cache_ttl if cache_ttl is not None else settings.moex_cache_ttl

        redis = get_redis()
        cached = None
        try:
            cached = await redis.get(cache_key)
        except Exception as exc:
            logger.warning("moex.cache_get_failed", error=str(exc))
        if cached:
            market_cache.labels(outcome="hit").inc()
            return json.loads(cached)

        market_cache.labels(outcome="miss").inc()

        @retry(
            reraise=True,
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=1, max=8),
            retry=retry_if_exception_type(
                (httpx.ConnectError, httpx.ReadTimeout, MoexError)
            ),
        )
        async def _do_request() -> dict[str, Any]:
            started = time.perf_counter()
            try:
                resp = await self._client.get(path, params=params)
            except httpx.HTTPError as exc:
                market_requests.labels(endpoint=path, status="error").inc()
                raise MoexError(f"network: {exc}") from exc
            finally:
                market_request_duration.labels(endpoint=path).observe(
                    time.perf_counter() - started
                )
            if resp.status_code == 429:
                market_requests.labels(endpoint=path, status="429").inc()
                raise MoexRateLimited("ISS rate-limited")
            if resp.status_code >= 500:
                market_requests.labels(endpoint=path, status=str(resp.status_code)).inc()
                raise MoexError(f"HTTP {resp.status_code}")
            if resp.status_code >= 400:
                market_requests.labels(endpoint=path, status=str(resp.status_code)).inc()
                raise MoexError(f"HTTP {resp.status_code}: {resp.text[:200]}")
            market_requests.labels(endpoint=path, status="ok").inc()
            return resp.json()

        data = await _do_request()
        try:
            await redis.setex(cache_key, ttl, json.dumps(data, default=str))
        except Exception as exc:
            logger.warning("moex.cache_set_failed", error=str(exc))
        return data

    # ------------------------------------------------------------------
    #  Public API
    # ------------------------------------------------------------------

    async def list_index_securities(
        self,
        index: str = IMOEX_INDEX,
    ) -> list[dict[str, Any]]:
        """List the constituents of an exchange index (default — IMOEX).

        Returns ticker, short name, weight in index, sector.
        """
        path = f"/statistics/engines/stock/markets/index/analytics/{index}.json"
        page_size = 100
        start = 0
        items: list[dict[str, Any]] = []
        while True:
            raw = await self._get(
                path,
                params={"limit": page_size, "start": start},
                cache_ttl=3600,
            )
            page = _iss_block_to_dicts(raw.get("analytics"))
            items.extend(page)
            cursor = _iss_block_to_dicts(raw.get("analytics.cursor"))
            total = int(cursor[0].get("TOTAL") or len(items)) if cursor else len(items)
            if len(items) >= total or not page:
                break
            start += len(page)
            if start > 1000:
                break
        # Map to a stable shape
        out = []
        for it in items:
            ticker = it.get("ticker") or it.get("secid") or it.get("SECID")
            if not ticker:
                continue
            out.append(
                {
                    "ticker": ticker,
                    "short_name": it.get("shortnames") or it.get("shortname") or ticker,
                    "weight": float(it.get("weight") or 0.0),
                    "sector": it.get("sectorname") or it.get("sector") or None,
                }
            )
        return out

    async def list_top_securities(
        self,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """List the most-traded shares on TQBR by value, with current price.

        Used for the /market screen as a default landing list.
        """
        path = f"/{SHARES_PATH}/securities.json"
        params = {
            "iss.only": "securities,marketdata",
            "securities.columns": "SECID,SHORTNAME,LATNAME,ISIN,PREVPRICE,LOTSIZE,CURRENCYID",
            "marketdata.columns": "SECID,LAST,VALTODAY,VOLTODAY,UPDATETIME",
        }
        raw = await self._get(path, params=params, cache_ttl=60)
        secs = {r["SECID"]: r for r in _iss_block_to_dicts(raw.get("securities"))}
        mds  = {r["SECID"]: r for r in _iss_block_to_dicts(raw.get("marketdata"))}
        merged: list[dict[str, Any]] = []
        for sid, s in secs.items():
            md = mds.get(sid, {})
            price = md.get("LAST") or s.get("PREVPRICE")
            merged.append(
                {
                    "ticker": sid,
                    "short_name": s.get("SHORTNAME"),
                    "latin_name": s.get("LATNAME"),
                    "isin": s.get("ISIN"),
                    "price": float(price) if price is not None else None,
                    "prev_price": float(s["PREVPRICE"]) if s.get("PREVPRICE") is not None else None,
                    "lot_size": int(s["LOTSIZE"]) if s.get("LOTSIZE") is not None else None,
                    "currency": s.get("CURRENCYID") or "RUB",
                    "value_today": float(md["VALTODAY"]) if md.get("VALTODAY") is not None else None,
                    "volume_today": int(md["VOLTODAY"]) if md.get("VOLTODAY") is not None else None,
                    "updated_at": md.get("UPDATETIME"),
                }
            )
        # sort by traded value desc; fall back to alphabetical when zero
        merged.sort(key=lambda r: (-(r.get("value_today") or 0.0), r["ticker"]))
        return merged[:limit]

    async def search_securities(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Free-text search by SECID / name (Russian or Latin)."""
        path = "/securities.json"
        params = {
            "q": query,
            "iss.only": "securities",
            "securities.columns": "secid,shortname,name,group,primary_boardid",
            "limit": limit,
        }
        raw = await self._get(path, params=params, cache_ttl=600)
        items = _iss_block_to_dicts(raw.get("securities"))
        out = []
        for it in items:
            # Restrict to stock shares on TQBR.
            if (it.get("group") or "").startswith("stock_shares") and (
                it.get("primary_boardid") in (None, "TQBR")
            ):
                out.append(
                    {
                        "ticker": it["secid"],
                        "short_name": it.get("shortname"),
                        "name": it.get("name"),
                    }
                )
        return out

    async def get_security(self, ticker: str) -> dict[str, Any] | None:
        """Detailed snapshot for one ticker (last price, lot, prev close)."""
        ticker = ticker.upper()
        path = f"/{SHARES_PATH}/securities/{ticker}.json"
        params = {
            "iss.only": "securities,marketdata",
            "securities.columns": "SECID,SHORTNAME,LATNAME,ISIN,SECNAME,LOTSIZE,CURRENCYID,PREVPRICE,PREVDATE",
            "marketdata.columns": "SECID,LAST,OPEN,LOW,HIGH,VALTODAY,VOLTODAY,UPDATETIME",
        }
        raw = await self._get(path, params=params, cache_ttl=60)
        secs = _iss_block_to_dicts(raw.get("securities"))
        if not secs:
            return None
        s = secs[0]
        mds = _iss_block_to_dicts(raw.get("marketdata"))
        md = mds[0] if mds else {}
        price = md.get("LAST") or s.get("PREVPRICE")
        return {
            "ticker": ticker,
            "short_name": s.get("SHORTNAME"),
            "latin_name": s.get("LATNAME"),
            "full_name": s.get("SECNAME"),
            "isin": s.get("ISIN"),
            "lot_size": int(s["LOTSIZE"]) if s.get("LOTSIZE") is not None else None,
            "currency": s.get("CURRENCYID") or "RUB",
            "price": float(price) if price is not None else None,
            "prev_price": float(s["PREVPRICE"]) if s.get("PREVPRICE") is not None else None,
            "prev_date": s.get("PREVDATE"),
            "open": float(md["OPEN"]) if md.get("OPEN") is not None else None,
            "low": float(md["LOW"]) if md.get("LOW") is not None else None,
            "high": float(md["HIGH"]) if md.get("HIGH") is not None else None,
            "value_today": float(md["VALTODAY"]) if md.get("VALTODAY") is not None else None,
            "volume_today": int(md["VOLTODAY"]) if md.get("VOLTODAY") is not None else None,
            "updated_at": md.get("UPDATETIME"),
        }

    async def get_quote(self, ticker: str) -> float | None:
        """Last traded price (falls back to previous close on closed market)."""
        snap = await self.get_security(ticker)
        return snap.get("price") if snap else None

    async def get_quotes(self, tickers: Iterable[str]) -> dict[str, float]:
        """Batch quote — one ISS call covers all shares on TQBR."""
        tickers_set = {t.upper() for t in tickers if t}
        if not tickers_set:
            return {}
        all_top = await self.list_top_securities(limit=500)
        out: dict[str, float] = {}
        for row in all_top:
            t = row["ticker"]
            if t in tickers_set and row.get("price") is not None:
                out[t] = float(row["price"])
        # Fill any missing one-by-one (rare — usually exotic shares not in top 500).
        for t in tickers_set - out.keys():
            try:
                p = await self.get_quote(t)
                if p is not None:
                    out[t] = p
            except MoexError as exc:
                logger.warning("moex.quote_failed", ticker=t, error=str(exc))
        return out

    async def get_history_candles(
        self,
        ticker: str,
        days: int = 365,
    ) -> list[dict[str, Any]]:
        """Daily OHLC history for one ticker, last N calendar days.

        Returns list of {date, open, close, low, high, volume} sorted ascending.
        Used for volatility computation.
        """
        ticker = ticker.upper()
        till = date.today()
        frm = till - timedelta(days=days)
        path = f"/history/{SHARES_PATH}/securities/{ticker}.json"
        # Pagination — ISS caps each page at 100 rows by default. We page until done.
        start = 0
        all_rows: list[dict[str, Any]] = []
        while True:
            params = {
                "from": frm.isoformat(),
                "till": till.isoformat(),
                "start": start,
                "iss.only": "history",
                "history.columns": "TRADEDATE,OPEN,LOW,HIGH,CLOSE,VOLUME",
            }
            raw = await self._get(path, params=params, cache_ttl=3600)
            page = _iss_block_to_dicts(raw.get("history"))
            if not page:
                break
            all_rows.extend(page)
            if len(page) < 100:
                break
            start += len(page)
            if start > 5000:  # hard safety stop
                break

        out = []
        for r in all_rows:
            close = r.get("CLOSE")
            if close is None:
                continue
            out.append(
                {
                    "date": r.get("TRADEDATE"),
                    "open": float(r["OPEN"]) if r.get("OPEN") is not None else None,
                    "low": float(r["LOW"]) if r.get("LOW") is not None else None,
                    "high": float(r["HIGH"]) if r.get("HIGH") is not None else None,
                    "close": float(close),
                    "volume": int(r["VOLUME"]) if r.get("VOLUME") is not None else None,
                }
            )
        out.sort(key=lambda r: r["date"] or "")
        return out


# ------------------------------------------------------------------
#  Module-level singleton
# ------------------------------------------------------------------

_client: MoexClient | None = None
_lock = asyncio.Lock()


def get_moex() -> MoexClient:
    """Return the singleton ISS client. Lazy-instantiated; thread-safe enough."""
    global _client
    if _client is None:
        _client = MoexClient()
    return _client


async def close_moex() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None
