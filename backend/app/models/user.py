"""User ORM model."""

from sqlalchemy import Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    display_currency: Mapped[str] = mapped_column(String(8), default="RUB", nullable=False)

    # --- Security extensions ---
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Encrypted TOTP secret (Fernet-wrapped base32 string). Never use the raw value
    # — always round-trip through `twofa_service.get_totp_secret` / `set_totp_secret`.
    totp_secret_encrypted: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # Incremented every time the user's sessions must be invalidated (password
    # change, password reset, explicit "log out everywhere"). Access tokens
    # embed the value in the `ver` claim — `deps.get_current_user` rejects any
    # token whose version is stale.
    token_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    portfolios: Mapped[list["Portfolio"]] = relationship(  # type: ignore[name-defined]
        "Portfolio",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    alerts: Mapped[list["Alert"]] = relationship(  # type: ignore[name-defined]
        "Alert",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    watchlist: Mapped[list["WatchlistItem"]] = relationship(  # type: ignore[name-defined]
        "WatchlistItem",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<User id={self.id} email={self.email!r}>"
