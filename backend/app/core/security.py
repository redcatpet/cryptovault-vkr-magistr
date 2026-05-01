"""Security primitives: password hashing and JWT handling."""

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Optional

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__rounds=settings.bcrypt_rounds,
)

TokenType = Literal["access", "refresh"]

# Precomputed bcrypt hash used by `authenticate()` to neutralise a timing
# side-channel: verifying against this dummy hash takes the same ~100 ms as
# verifying against a real user's hash, so an attacker can't tell from the
# response time whether the submitted email actually exists.
_DUMMY_PASSWORD_HASH = pwd_context.hash("____authenticate_timing_neutraliser____")


def dummy_password_hash() -> str:
    return _DUMMY_PASSWORD_HASH


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a bcrypt hash."""
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except Exception:
        return False


def _create_token(
    subject: str | int,
    token_type: TokenType,
    expires_delta: timedelta,
    token_version: int,
    extra: Optional[dict[str, Any]] = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(subject),
        "type": token_type,
        "ver": int(token_version),  # bumps on password change / forced logout
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
        "jti": secrets.token_urlsafe(16),  # unique per-issue id
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def create_access_token(
    subject: str | int,
    token_version: int = 0,
    extra: Optional[dict[str, Any]] = None,
) -> str:
    return _create_token(
        subject,
        "access",
        timedelta(minutes=settings.access_token_expire_minutes),
        token_version,
        extra,
    )


def create_refresh_token(
    subject: str | int,
    token_version: int = 0,
    extra: Optional[dict[str, Any]] = None,
) -> str:
    return _create_token(
        subject,
        "refresh",
        timedelta(days=settings.refresh_token_expire_days),
        token_version,
        extra,
    )


def decode_token(token: str, expected_type: TokenType | None = None) -> dict[str, Any]:
    """Decode and validate a JWT. Raises JWTError on failure.

    A generic "Invalid token" message is used for type mismatches so the
    error surface doesn't leak which claim failed validation.
    """
    payload = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    if expected_type and payload.get("type") != expected_type:
        raise JWTError("Invalid token")
    return payload
