"""Two-factor authentication service (TOTP + recovery codes)."""

from __future__ import annotations

import base64
import io
import secrets
from datetime import datetime, timedelta, timezone

import pyotp
import qrcode
from fastapi import HTTPException, status
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import hash_password, verify_password
from app.models.auth import LoginChallenge, TwoFactorRecoveryCode
from app.models.user import User
from app.services.tokens import (
    decrypt_secret,
    encrypt_secret,
    generate_token,
    hash_token,
)


# ---------------------------------------------------------------- TOTP secret round-trip


def set_totp_secret(user: User, raw_secret: str | None) -> None:
    """Encrypt and store a raw TOTP secret on the user record."""
    user.totp_secret_encrypted = encrypt_secret(raw_secret) if raw_secret else None


def get_totp_secret(user: User) -> str | None:
    if not user.totp_secret_encrypted:
        return None
    return decrypt_secret(user.totp_secret_encrypted)


# ---------------------------------------------------------------- TOTP setup


def _new_secret() -> str:
    return pyotp.random_base32()


def build_provisioning_uri(user: User, secret: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(
        name=user.email,
        issuer_name=settings.totp_issuer,
    )


def qr_png_data_url(provisioning_uri: str) -> str:
    """Return a data:image/png;base64,... URL for the QR code."""
    img = qrcode.make(provisioning_uri)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


async def init_setup(db: AsyncSession, user: User) -> tuple[str, str, str]:
    """Start 2FA enrollment. Returns (secret, provisioning_uri, qr_data_url).

    The secret is stored (encrypted) on the user record but `totp_enabled` stays
    False — the user must confirm by submitting a TOTP code in `verify_setup`
    before we flip the flag on.
    """
    if user.totp_enabled:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="2FA is already enabled")
    secret = _new_secret()
    set_totp_secret(user, secret)
    await db.commit()
    await db.refresh(user)
    uri = build_provisioning_uri(user, secret)
    return secret, uri, qr_png_data_url(uri)


def _verify_totp(secret: str, code: str) -> bool:
    totp = pyotp.TOTP(secret)
    # valid_window=1 allows the clock to be ±30s off (practical for mobile).
    return totp.verify(code, valid_window=1)


async def verify_setup(db: AsyncSession, user: User, code: str) -> list[str]:
    """Confirm the 6-digit code, enable 2FA, and return freshly-issued recovery codes."""
    if user.totp_enabled:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="2FA is already enabled")
    secret = get_totp_secret(user)
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Initialize 2FA setup first via POST /auth/2fa/setup/init",
        )
    if not _verify_totp(secret, code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid TOTP code")

    user.totp_enabled = True

    # Wipe any pre-existing recovery codes (shouldn't exist, but be safe).
    await db.execute(delete(TwoFactorRecoveryCode).where(TwoFactorRecoveryCode.user_id == user.id))

    raw_codes: list[str] = []
    for _ in range(settings.totp_recovery_codes_count):
        raw = _make_recovery_code()
        raw_codes.append(raw)
        db.add(TwoFactorRecoveryCode(user_id=user.id, code_hash=hash_password(raw)))

    await db.commit()
    return raw_codes


def _make_recovery_code() -> str:
    """8 hex groups separated with '-' → easy to type, ~64 bits of entropy."""
    raw = secrets.token_hex(8).upper()
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:12]}-{raw[12:16]}"


# ---------------------------------------------------------------- TOTP disable


async def disable(db: AsyncSession, user: User, password: str, code: str) -> None:
    """Disable 2FA. Requires current password AND a valid TOTP/recovery code."""
    if not verify_password(password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid password")

    secret = get_totp_secret(user)
    ok_totp = bool(secret) and _verify_totp(secret, code)
    ok_recovery = False
    if not ok_totp:
        ok_recovery = await _consume_recovery_code(db, user, code)
    if not (ok_totp or ok_recovery):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid 2FA code")

    user.totp_enabled = False
    set_totp_secret(user, None)
    await db.execute(delete(TwoFactorRecoveryCode).where(TwoFactorRecoveryCode.user_id == user.id))
    await db.commit()


async def _consume_recovery_code(db: AsyncSession, user: User, raw: str) -> bool:
    result = await db.scalars(
        select(TwoFactorRecoveryCode).where(
            TwoFactorRecoveryCode.user_id == user.id,
            TwoFactorRecoveryCode.used_at.is_(None),
        )
    )
    candidates = list(result.all())
    for code in candidates:
        if verify_password(raw, code.code_hash):
            code.used_at = datetime.now(timezone.utc)
            await db.flush()
            return True
    return False


# ---------------------------------------------------------------- Login step 2


async def create_login_challenge(db: AsyncSession, user: User) -> str:
    """Create a new challenge and return the RAW id (to send to the client).
    Only the SHA-256 hash is persisted."""
    raw_id = generate_token(32)
    expires = datetime.now(timezone.utc) + timedelta(seconds=settings.login_challenge_ttl_seconds)
    challenge = LoginChallenge(
        challenge_id_hash=hash_token(raw_id),
        user_id=user.id,
        expires_at=expires,
    )
    db.add(challenge)
    await db.commit()
    return raw_id


async def verify_login_challenge(db: AsyncSession, raw_id: str, code: str) -> User:
    challenge = await db.scalar(
        select(LoginChallenge).where(LoginChallenge.challenge_id_hash == hash_token(raw_id))
    )
    if not challenge:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown 2FA challenge")
    now = datetime.now(timezone.utc)
    exp = challenge.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if challenge.consumed_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Challenge already consumed")
    if exp < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Challenge expired — please login again")
    if challenge.failed_attempts >= 5:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many attempts — please login again")

    user = await db.get(User, challenge.user_id)
    secret = get_totp_secret(user) if user else None
    if not user or not secret or not user.totp_enabled:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="2FA not enabled for this account")

    ok_totp = _verify_totp(secret, code)
    ok_recovery = False
    if not ok_totp:
        ok_recovery = await _consume_recovery_code(db, user, code)
    if not (ok_totp or ok_recovery):
        # Atomic increment to avoid a race between concurrent failing attempts.
        await db.execute(
            update(LoginChallenge)
            .where(LoginChallenge.id == challenge.id)
            .values(failed_attempts=LoginChallenge.failed_attempts + 1)
        )
        await db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid 2FA code")

    challenge.consumed_at = now
    await db.commit()
    return user


async def count_unused_recovery_codes(db: AsyncSession, user: User) -> int:
    result = await db.scalars(
        select(TwoFactorRecoveryCode).where(
            TwoFactorRecoveryCode.user_id == user.id,
            TwoFactorRecoveryCode.used_at.is_(None),
        )
    )
    return len(list(result.all()))


async def regenerate_recovery_codes(db: AsyncSession, user: User, password: str, code: str) -> list[str]:
    """Invalidate all existing recovery codes and issue a fresh set."""
    if not verify_password(password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid password")
    secret = get_totp_secret(user)
    if not user.totp_enabled or not secret:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="2FA is not enabled")
    if not _verify_totp(secret, code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid TOTP code")

    await db.execute(delete(TwoFactorRecoveryCode).where(TwoFactorRecoveryCode.user_id == user.id))
    raw_codes = []
    for _ in range(settings.totp_recovery_codes_count):
        raw = _make_recovery_code()
        raw_codes.append(raw)
        db.add(TwoFactorRecoveryCode(user_id=user.id, code_hash=hash_password(raw)))
    await db.commit()
    return raw_codes


# ---------------------------------------------------------------- Housekeeping


async def purge_expired_challenges(db: AsyncSession) -> int:
    """Delete consumed or expired challenges older than 1 day. Returns count."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=1)
    result = await db.execute(
        delete(LoginChallenge).where(LoginChallenge.expires_at < cutoff)
    )
    await db.commit()
    return result.rowcount or 0
