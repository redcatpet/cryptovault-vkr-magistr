"""Async SQLAlchemy engine and session factory."""

import os

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings

# SQL echo is opt-in via explicit env flag; tying it to APP_DEBUG polluted logs.
_db_echo = os.getenv("DB_ECHO", "").lower() in ("1", "true", "yes")

# SQLite can't use a non-default pool; skip pool config for sqlite URLs.
_is_sqlite = settings.database_url.startswith("sqlite")
_engine_kwargs: dict = dict(echo=_db_echo, pool_pre_ping=True, future=True)
if not _is_sqlite:
    _engine_kwargs.update(pool_size=20, max_overflow=40)

engine = create_async_engine(settings.database_url, **_engine_kwargs)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)


async def get_db() -> AsyncSession:  # type: ignore[misc]
    """FastAPI dependency that yields a database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
