"""Secure token generation, hashing, and symmetric encryption helpers.

Tokens are sent to the user in raw form (URL-safe base64), but stored as
SHA-256 hashes — this way if the tokens table leaks, nobody can use the
hashes to actually verify anything.

For sensitive data that must be round-tripped (TOTP secrets), we use Fernet
symmetric encryption with a key from the environment.
"""

import hashlib
import secrets
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


def generate_token(bytes_length: int = 32) -> str:
    """Generate a URL-safe random token."""
    return secrets.token_urlsafe(bytes_length)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def constant_time_compare(a: str, b: str) -> bool:
    return secrets.compare_digest(a, b)


# -------------------- Symmetric encryption (Fernet) --------------------


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    key = settings.totp_encryption_key.encode("ascii")
    return Fernet(key)


def encrypt_secret(plain: str) -> str:
    """Encrypt a UTF-8 string, returning a URL-safe base64 ciphertext."""
    return _fernet().encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt_secret(token: str) -> str | None:
    """Decrypt a Fernet token back to a UTF-8 string, or None on any failure
    (bad key, tampered ciphertext, empty input)."""
    if not token:
        return None
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None
