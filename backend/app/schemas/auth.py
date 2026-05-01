"""Auth-related schemas."""

from typing import Literal, Union

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenPair(BaseModel):
    kind: Literal["tokens"] = "tokens"
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class TwoFactorChallenge(BaseModel):
    kind: Literal["2fa_required"] = "2fa_required"
    challenge_id: str
    expires_in: int


# Discriminated union so the frontend can tell the two cases apart.
LoginResponse = Union[TokenPair, TwoFactorChallenge]


class RefreshRequest(BaseModel):
    # Optional — the refresh token is usually supplied via the HttpOnly cookie;
    # this is a fallback for non-browser clients.
    refresh_token: str | None = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=8, max_length=256)


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=8, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)


class TwoFactorVerifyLoginRequest(BaseModel):
    challenge_id: str = Field(min_length=8, max_length=256)
    code: str = Field(min_length=4, max_length=32)


# ------------------- 2FA management -------------------


class TwoFactorSetupInitResponse(BaseModel):
    secret: str
    provisioning_uri: str
    qr_code: str  # data:image/png;base64,...


class TwoFactorVerifySetupRequest(BaseModel):
    code: str = Field(min_length=6, max_length=8)


class TwoFactorVerifySetupResponse(BaseModel):
    recovery_codes: list[str]


class TwoFactorDisableRequest(BaseModel):
    password: str = Field(min_length=1)
    code: str = Field(min_length=4, max_length=32)


class TwoFactorRegenerateRequest(BaseModel):
    password: str = Field(min_length=1)
    code: str = Field(min_length=6, max_length=8)


class TwoFactorStatus(BaseModel):
    enabled: bool
    has_pending_setup: bool  # secret exists but not yet confirmed
    recovery_codes_remaining: int
