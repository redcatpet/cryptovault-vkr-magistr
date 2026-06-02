"""FastAPI application entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.core.metrics import app_info
from app.db.base import Base
from app.db.redis import close_redis, init_redis
from app.db.session import engine
from app import models  # noqa: F401 — registers models on Base.metadata
from app.integrations.moex import close_moex
from app.workers.scheduler import start_scheduler, stop_scheduler

configure_logging(debug=settings.app_debug)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("startup", env=settings.app_env, debug=settings.app_debug)
    # Dev mode: create schema without Alembic so SQLite / quick starts work.
    if settings.app_init_db:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("db.schema_initialized")
    # Eagerly create Redis connection (non-fatal if it fails here).
    await init_redis()
    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()
        await close_moex()
        await close_redis()
        await engine.dispose()
        logger.info("shutdown")


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description=(
        "REST API of the RiskVault B2C financial-asset management platform. "
        "Provides authentication, portfolio and transaction management, "
        "market data (via Moscow Exchange ISS), portfolio analytics, "
        "risk-grouping of securities by annualised volatility, "
        "risk-oriented portfolio recommendations, price alerts and watchlists."
    ),
    openapi_url=f"{settings.api_v1_prefix}/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Prometheus: /metrics ------------------------------------------------
# Standard HTTP metrics (request counts, latency histograms, sizes) are
# exposed automatically. Custom business metrics live in app/core/metrics.py.
_instrumentator = (
    Instrumentator(
        should_group_status_codes=True,
        should_ignore_untemplated=True,
        should_respect_env_var=False,
        excluded_handlers=["/metrics", "/health", "/ready"],
    )
    .instrument(app)
    .expose(app, endpoint="/metrics", include_in_schema=False)
)

# Static app info (appears as a gauge with labels so dashboards can filter by env).
app_info.labels(version="0.1.0", env=settings.app_env).set(1)

app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.get("/health", tags=["system"])
async def health() -> JSONResponse:
    """Liveness probe."""
    return JSONResponse({"status": "ok"})


@app.get("/ready", tags=["system"])
async def ready() -> JSONResponse:
    """Readiness probe — verifies Redis and DB connectivity."""
    checks: dict[str, str] = {"redis": "unknown", "db": "unknown"}
    status_code = 200
    try:
        redis = await init_redis()
        await redis.ping()
        checks["redis"] = "ok"
    except Exception as exc:
        checks["redis"] = f"error: {exc}"
        status_code = 503
    try:
        async with engine.connect() as conn:
            await conn.exec_driver_sql("SELECT 1")
        checks["db"] = "ok"
    except Exception as exc:
        checks["db"] = f"error: {exc}"
        status_code = 503
    return JSONResponse({"status": "ok" if status_code == 200 else "degraded", **checks}, status_code=status_code)


@app.get("/", tags=["system"])
async def root() -> dict:
    return {
        "app": settings.app_name,
        "version": "0.1.0",
        "docs": "/docs",
        "api": settings.api_v1_prefix,
    }
