"""Authentication service: registration, login (with 2FA), token refresh,
email verification, and password reset."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from jose import JWTError
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.core.metrics import login_attempts, registered_users
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    dummy_password_hash,
    hash_password,
    verify_password,
)
from app.db.redis import get_redis
from app.models.auth import (
    EmailVerificationToken,
    LoginChallenge,
    PasswordResetToken,
)
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenPair
from app.services import mailer, tokens as token_svc, twofa_service

logger = get_logger(__name__)


# ------------------------------------------------------------------ utilities


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(ts: datetime) -> datetime:
    return ts if ts.tzinfo is not None else ts.replace(tzinfo=timezone.utc)


# ------------------------------------------------------------------ rate-limit (Redis)


async def check_login_rate_limit(ip: str | None, email: str) -> None:
    """Sliding-60s window: reject if more than N failed POSTs /auth/login from
    this (ip + email) combo. Best-effort — if Redis is unavailable, don't block.
    """
    if not ip:
        return
    key = f"ratelimit:login:{ip}:{email.lower()}"
    try:
        r = get_redis()
        count = await r.incr(key)
        if count == 1:
            await r.expire(key, 60)
        if count > settings.login_rate_limit_per_minute:
            login_attempts.labels(outcome="rate_limited").inc()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many login attempts. Please wait a minute.",
            )
    except HTTPException:
        raise
    except Exception:  # pragma: no cover
        # Rate-limiter should fail open, not break logins when Redis is down.
        pass


# ------------------------------------------------------------------ registration


async def register_user(db: AsyncSession, payload: RegisterRequest) -> User:
    existing = await db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User with this email already exists",
        )
    user = User(
        email=payload.email.lower(),
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        display_currency="RUB",
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User with this email already exists",
        )
    await db.refresh(user)
    registered_users.inc()
    try:
        await send_verification_email(db, user)
    except Exception as exc:  # pragma: no cover
        logger.warning("auth.verification_email_failed", user_id=user.id, error=str(exc))
    return user


# ------------------------------------------------------------------ email verification


_RESEND_COOLDOWN_SECONDS = 60


async def _resend_cooldown(email: str) -> None:
    """Throttle verification-resend and password-reset requests per email."""
    try:
        r = get_redis()
        key = f"cooldown:resend:{email.lower()}"
        ok = await r.set(key, "1", ex=_RESEND_COOLDOWN_SECONDS, nx=True)
        if not ok:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Please wait before requesting another email.",
            )
    except HTTPException:
        raise
    except Exception:  # pragma: no cover
        pass


async def send_verification_email(db: AsyncSession, user: User) -> str:
    # Invalidate any still-valid verification tokens for this user.
    await db.execute(
        delete(EmailVerificationToken).where(
            EmailVerificationToken.user_id == user.id,
            EmailVerificationToken.used_at.is_(None),
        )
    )

    raw = token_svc.generate_token(32)
    ttl = timedelta(hours=settings.email_verification_ttl_hours)
    record = EmailVerificationToken(
        user_id=user.id,
        token_hash=token_svc.hash_token(raw),
        expires_at=_utc_now() + ttl,
    )
    db.add(record)
    await db.commit()

    link = f"{settings.public_web_url.rstrip('/')}/verify-email?token={raw}"
    subject, body = mailer.build_verification_email(
        user.full_name, link, settings.email_verification_ttl_hours
    )
    await mailer.send(db, to=user.email, subject=subject, body=body, link=link)
    return raw


async def verify_email(db: AsyncSession, raw_token: str) -> User:
    token_hash = token_svc.hash_token(raw_token)
    record = await db.scalar(
        select(EmailVerificationToken).where(EmailVerificationToken.token_hash == token_hash)
    )
    if not record:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid verification token")
    if record.used_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Verification token already used")
    if _ensure_utc(record.expires_at) < _utc_now():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Verification token expired")

    user = await db.get(User, record.user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User not found")

    user.email_verified = True
    record.used_at = _utc_now()
    await db.commit()
    await db.refresh(user)
    return user


async def resend_verification_email(db: AsyncSession, email: str) -> None:
    """Idempotent resend — silent success even if the email doesn't exist so we
    don't leak which emails are registered. Throttled per address."""
    user = await db.scalar(select(User).where(User.email == email.lower()))
    if not user or user.email_verified:
        return
    try:
        await _resend_cooldown(email)
    except HTTPException:
        # Silent on cooldown so the caller doesn't learn timing info.
        return
    try:
        await send_verification_email(db, user)
    except Exception as exc:  # pragma: no cover
        logger.warning("auth.resend_failed", error=str(exc))


# ------------------------------------------------------------------ login (step 1)


async def _get_active_user_timing_safe(
    db: AsyncSession, email: str, password: str
) -> User:
    """Verify credentials without leaking (via timing) whether the email exists.

    We always run bcrypt.verify once — either against the user's real hash or a
    precomputed dummy of equal computational cost.
    """
    user = await db.scalar(select(User).where(User.email == email.lower()))
    hashed = user.hashed_password if user else dummy_password_hash()
    ok = verify_password(password, hashed)
    if not user or not ok:
        login_attempts.labels(outcome="wrong_credentials").inc()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        login_attempts.labels(outcome="disabled").inc()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled",
        )
    if settings.require_email_verified and not user.email_verified:
        login_attempts.labels(outcome="unverified").inc()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email is not verified. Check your inbox or request a new verification link.",
        )
    login_attempts.labels(outcome="success").inc()
    return user


async def authenticate(db: AsyncSession, payload: LoginRequest) -> User:
    return await _get_active_user_timing_safe(db, payload.email, payload.password)


async def login_step1(db: AsyncSession, payload: LoginRequest):
    """Start a login flow. Returns either a TokenPair (no 2FA) or a dict with
    `challenge_id` (2FA required)."""
    user = await _get_active_user_timing_safe(db, payload.email, payload.password)
    if user.totp_enabled:
        raw_cid = await twofa_service.create_login_challenge(db, user)
        return {
            "challenge_id": raw_cid,
            "expires_in": settings.login_challenge_ttl_seconds,
        }
    return issue_tokens(user)


async def login_step2(db: AsyncSession, challenge_id: str, code: str) -> TokenPair:
    user = await twofa_service.verify_login_challenge(db, challenge_id, code)
    return issue_tokens(user)


def issue_tokens(user: User) -> TokenPair:
    ver = int(user.token_version or 0)
    return TokenPair(
        access_token=create_access_token(user.id, ver, {"email": user.email}),
        refresh_token=create_refresh_token(user.id, ver),
    )


async def refresh_tokens(db: AsyncSession, refresh_token: str) -> TokenPair:
    try:
        payload = decode_token(refresh_token, expected_type="refresh")
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )
    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    user = await db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or disabled",
        )
    if int(payload.get("ver", 0)) != int(user.token_version or 0):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token revoked",
        )
    return issue_tokens(user)


# ------------------------------------------------------------------ password change / reset


async def change_password(
    db: AsyncSession, user: User, current_password: str, new_password: str
) -> None:
    if not verify_password(current_password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )
    user.hashed_password = hash_password(new_password)
    user.token_version = int(user.token_version or 0) + 1  # invalidate all sessions
    # Also purge outstanding login challenges.
    await db.execute(delete(LoginChallenge).where(LoginChallenge.user_id == user.id))
    await db.commit()


async def request_password_reset(db: AsyncSession, email: str) -> None:
    """Send a password-reset email. Always silent-success to avoid email enumeration."""
    user = await db.scalar(select(User).where(User.email == email.lower()))
    if not user or not user.is_active:
        return
    try:
        await _resend_cooldown(email)
    except HTTPException:
        return

    # Invalidate previous unused reset tokens.
    await db.execute(
        delete(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
    )
    raw = token_svc.generate_token(32)
    ttl = timedelta(minutes=settings.password_reset_ttl_minutes)
    record = PasswordResetToken(
        user_id=user.id,
        token_hash=token_svc.hash_token(raw),
        expires_at=_utc_now() + ttl,
    )
    db.add(record)
    await db.commit()

    link = f"{settings.public_web_url.rstrip('/')}/reset-password?token={raw}"
    subject, body = mailer.build_password_reset_email(
        user.full_name, link, settings.password_reset_ttl_minutes
    )
    await mailer.send(db, to=user.email, subject=subject, body=body, link=link)


async def reset_password(db: AsyncSession, raw_token: str, new_password: str) -> None:
    token_hash = token_svc.hash_token(raw_token)
    record = await db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    )
    if not record:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid reset token")
    if record.used_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Token already used")
    if _ensure_utc(record.expires_at) < _utc_now():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Token expired")

    user = await db.get(User, record.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User not found")

    user.hashed_password = hash_password(new_password)
    user.token_version = int(user.token_version or 0) + 1  # invalidate all sessions
    record.used_at = _utc_now()

    # Invalidate any other outstanding reset tokens for this user.
    await db.execute(
        delete(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.id != record.id,
        )
    )
    # Invalidate outstanding login challenges so in-flight logins can't use them.
    await db.execute(
        delete(LoginChallenge).where(LoginChallenge.user_id == user.id)
    )
    await db.commit()


async def logout_user(db: AsyncSession, user: User) -> None:
    """Log out everywhere by bumping token_version and clearing challenges."""
    user.token_version = int(user.token_version or 0) + 1
    await db.execute(delete(LoginChallenge).where(LoginChallenge.user_id == user.id))
    await db.commit()
