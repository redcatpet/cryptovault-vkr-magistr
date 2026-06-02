"""API v1 root router — aggregates all feature routers."""

from fastapi import APIRouter

from app.api.v1.routes import (
    alerts,
    analytics,
    auth,
    dev,
    market,
    portfolio,
    risk_groups,
    risk_profile,
    users,
    watchlist,
)
from app.core.config import settings

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(market.router)
api_router.include_router(portfolio.router)
api_router.include_router(analytics.router)
api_router.include_router(alerts.router)
api_router.include_router(watchlist.router)
api_router.include_router(risk_profile.router)
api_router.include_router(risk_groups.router)

# Dev-only endpoints (mail outbox inspection, etc.)
if settings.app_debug and settings.mail_mode == "console":
    api_router.include_router(dev.router)
