"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import List

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET_KEY = "change-me-in-production-please-use-long-random-string"
# Fernet default — 32-byte base64 key. Safe only in development.
DEFAULT_TOTP_KEY = "zJk0bBQ9rCKp_YfJ5oM5mZtWnWPFQ9X2nQm7GZL-6hY="


class Settings(BaseSettings):
    """All runtime settings for the RiskVault backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- App ---
    app_name: str = "RiskVault — Financial Asset Management Platform"
    app_env: str = "development"
    app_debug: bool = True
    api_v1_prefix: str = "/api/v1"

    # --- Security ---
    secret_key: str = Field(
        default=DEFAULT_SECRET_KEY,
        description="Secret for signing JWTs",
    )
    # Fernet key (urlsafe base64, 32 bytes raw) used to encrypt sensitive fields
    # like user.totp_secret at rest. Rotating this key invalidates all stored
    # 2FA secrets — users must re-enrol. In production, store in secrets manager.
    totp_encryption_key: str = Field(default=DEFAULT_TOTP_KEY)

    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    bcrypt_rounds: int = 12

    # Cookie name for the refresh token (HttpOnly, Secure in prod).
    refresh_cookie_name: str = "refresh_token"
    refresh_cookie_secure: bool = False  # set true in prod when HTTPS is terminated upstream
    refresh_cookie_samesite: str = "lax"  # "strict" | "lax" | "none"

    # Login brute-force protection (Redis sliding-window).
    login_rate_limit_per_minute: int = 10

    @model_validator(mode="after")
    def _enforce_production_secrets(self) -> "Settings":
        if self.app_env == "production":
            problems = []
            if self.secret_key == DEFAULT_SECRET_KEY or "change-me" in self.secret_key:
                problems.append("SECRET_KEY is still the default — generate a new one")
            if self.totp_encryption_key == DEFAULT_TOTP_KEY:
                problems.append("TOTP_ENCRYPTION_KEY is the default — rotate before production")
            if self.postgres_password == "riskvault":
                problems.append("POSTGRES_PASSWORD is the default — change it")
            if problems:
                raise ValueError(
                    "Production configuration problems detected:\n  - "
                    + "\n  - ".join(problems)
                )
        return self

    # --- Database ---
    # Full override (takes priority over postgres_* fields). Useful for SQLite: sqlite+aiosqlite:///./dev.db
    database_url_override: str = ""
    database_sync_url_override: str = ""

    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_user: str = "riskvault"
    postgres_password: str = "riskvault"
    postgres_db: str = "riskvault"

    # Create all tables on startup instead of running Alembic migrations (dev-only).
    app_init_db: bool = False

    @property
    def database_url(self) -> str:
        if self.database_url_override:
            return self.database_url_override
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def database_sync_url(self) -> str:
        if self.database_sync_url_override:
            return self.database_sync_url_override
        if self.database_url_override.startswith("sqlite+aiosqlite"):
            return self.database_url_override.replace("sqlite+aiosqlite", "sqlite", 1)
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    # --- Redis ---
    # Set to true to use an in-process fakeredis backend (no external service).
    use_fake_redis: bool = False

    redis_host: str = "redis"
    redis_port: int = 6379
    redis_db: int = 0

    @property
    def redis_url(self) -> str:
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"

    # --- MOEX ISS (Moscow Exchange) ---
    moex_base_url: str = "https://iss.moex.com/iss"
    moex_cache_ttl: int = 60       # live quotes; history overrides to 1h.
    moex_timeout: float = 15.0
    # Which exchange index defines the analysable universe of shares.
    moex_index: str = "IMOEX"

    # --- CORS ---
    # Stored as a comma-separated string to avoid pydantic-settings JSON parsing.
    # Accessed via `settings.cors_origins` (list) below.
    cors_origins_raw: str = Field(
        default="http://localhost:5173,http://localhost:3000,http://localhost,http://127.0.0.1:5173",
        alias="CORS_ORIGINS",
    )

    @property
    def cors_origins(self) -> List[str]:
        return [v.strip() for v in self.cors_origins_raw.split(",") if v.strip()]

    # --- Workers ---
    price_refresh_interval: int = 60  # seconds
    alert_check_interval: int = 30  # seconds

    # --- Mail ---
    # "console" — log emails to stdout and store in the dev_outbox table
    # "smtp"    — real SMTP delivery via aiosmtplib
    mail_mode: str = "console"
    mail_from: str = "RiskVault <no-reply@riskvault.local>"
    mail_smtp_host: str = "localhost"
    mail_smtp_port: int = 1025
    mail_smtp_user: str = ""
    mail_smtp_password: str = ""
    mail_smtp_tls: bool = False
    mail_smtp_starttls: bool = False

    # Public URL where the frontend is reachable (used to build links in emails).
    public_web_url: str = "http://localhost:5173"

    # --- Auth / 2FA / tokens ---
    # If true, unverified users cannot log in (set per deployment).
    require_email_verified: bool = False
    email_verification_ttl_hours: int = 24
    password_reset_ttl_minutes: int = 60
    login_challenge_ttl_seconds: int = 300  # 5 minutes
    totp_issuer: str = "RiskVault"
    totp_recovery_codes_count: int = 10


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
