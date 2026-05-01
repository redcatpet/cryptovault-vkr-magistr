"""Redis client singleton. Supports real Redis and an in-process fakeredis backend."""

import asyncio

from redis.asyncio import Redis, from_url

from app.core.config import settings

_redis: Redis | None = None
_init_lock = asyncio.Lock()


def _build_client() -> Redis:
    if settings.use_fake_redis:
        try:
            import fakeredis.aioredis as fakeredis_aio  # type: ignore
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "USE_FAKE_REDIS is true but fakeredis is not installed. "
                "Install it with: pip install fakeredis"
            ) from exc
        return fakeredis_aio.FakeRedis(decode_responses=True, encoding="utf-8")
    return from_url(settings.redis_url, decode_responses=True, encoding="utf-8")


async def init_redis() -> Redis:
    """Initialise the Redis client once (safe under concurrent callers)."""
    global _redis
    if _redis is not None:
        return _redis
    async with _init_lock:
        if _redis is None:
            _redis = _build_client()
    return _redis


def get_redis() -> Redis:
    """Return the Redis client. Falls back to sync-creation on first access to
    keep legacy sync code paths working, but prefer `init_redis()` at startup."""
    global _redis
    if _redis is None:
        _redis = _build_client()
    return _redis


async def close_redis() -> None:
    global _redis
    if _redis is not None:
        try:
            await _redis.aclose()
        except Exception:
            pass
        _redis = None
