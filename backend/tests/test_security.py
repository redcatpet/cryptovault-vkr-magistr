"""Tests for security primitives (password hashing + JWT)."""

import pytest
from jose import JWTError

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_password_hash_roundtrip() -> None:
    pw = "super-secret-password-42"
    hashed = hash_password(pw)
    assert hashed != pw
    assert verify_password(pw, hashed) is True
    assert verify_password("wrong", hashed) is False


def test_access_token_includes_type() -> None:
    token = create_access_token(1)
    payload = decode_token(token, expected_type="access")
    assert payload["sub"] == "1"
    assert payload["type"] == "access"


def test_refresh_token_rejected_as_access() -> None:
    token = create_refresh_token(1)
    with pytest.raises(JWTError):
        decode_token(token, expected_type="access")


def test_tampered_token_rejected() -> None:
    """Tampering ANY part of the signature must cause verification to fail.

    JWT layout: header.payload.signature. We flip several chars in the middle
    of the signature — cryptographically impossible to forge a valid HMAC this
    way, so jose must raise JWTError (or a subclass like JWTClaimsError /
    JWTSignatureError / DecodeError — all inherit from JWTError).
    """
    token = create_access_token(1)
    header, payload, signature = token.rsplit(".", 2)
    assert len(signature) > 10
    # Flip 3 chars in the middle to guarantee the HMAC check fails.
    mid = len(signature) // 2
    flipped = "".join(
        ("B" if c == "A" else "A") for c in signature[mid : mid + 3]
    )
    tampered_sig = signature[:mid] + flipped + signature[mid + 3 :]
    tampered = f"{header}.{payload}.{tampered_sig}"
    assert tampered != token
    with pytest.raises(JWTError):
        decode_token(tampered)
