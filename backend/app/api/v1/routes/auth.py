"""Auth endpoints: registration, login (with optional 2FA), token refresh,
email verification, password reset, and 2FA management.

Refresh tokens are delivered via an HttpOnly cookie (never exposed to JS) so
an XSS on the SPA can't steal long-lived credentials. The body still includes
the refresh token for non-browser clients (Swagger, curl, native mobile)."""

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    LoginResponse,
    RefreshRequest,
    RegisterRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    TokenPair,
    TwoFactorChallenge,
    TwoFactorDisableRequest,
    TwoFactorRegenerateRequest,
    TwoFactorSetupInitResponse,
    TwoFactorStatus,
    TwoFactorVerifyLoginRequest,
    TwoFactorVerifySetupRequest,
    TwoFactorVerifySetupResponse,
    VerifyEmailRequest,
)
from app.schemas.user import UserRead
from app.services import auth_service, twofa_service

router = APIRouter(prefix="/auth", tags=["auth"])


# ------------------------------------------------------------ cookie helpers


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite=settings.refresh_cookie_samesite,  # type: ignore[arg-type]
        max_age=settings.refresh_token_expire_days * 24 * 3600,
        path="/",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(key=settings.refresh_cookie_name, path="/")


# --------------------------------------------------------- register / login


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)) -> User:
    return await auth_service.register_user(db, payload)


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """Step 1 of login. Returns either a token pair (no 2FA) or a 2FA challenge.

    On success the refresh token is ALSO set as an HttpOnly cookie.
    """
    client_ip = request.client.host if request.client else None
    await auth_service.check_login_rate_limit(client_ip, payload.email)

    result = await auth_service.login_step1(db, payload)
    if isinstance(result, TokenPair):
        _set_refresh_cookie(response, result.refresh_token)
        return result
    return TwoFactorChallenge(**result)


@router.post("/login/2fa", response_model=TokenPair)
async def login_2fa(
    payload: TwoFactorVerifyLoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> TokenPair:
    """Step 2 of login — submit the TOTP/recovery code."""
    tokens = await auth_service.login_step2(db, payload.challenge_id, payload.code)
    _set_refresh_cookie(response, tokens.refresh_token)
    return tokens


@router.post("/login/oauth", response_model=TokenPair, include_in_schema=False)
async def login_oauth(
    form: OAuth2PasswordRequestForm = Depends(),
    response: Response = None,  # type: ignore[assignment]
    db: AsyncSession = Depends(get_db),
) -> TokenPair:
    """OAuth2-compatible endpoint (for Swagger's 'Authorize' button).
    Rejects accounts with 2FA enabled because Swagger can't complete step 2."""
    user = await auth_service.authenticate(
        db, LoginRequest(email=form.username, password=form.password)
    )
    if user.totp_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="2FA-enabled accounts must log in via /auth/login + /auth/login/2fa",
        )
    tokens = auth_service.issue_tokens(user)
    if response is not None:
        _set_refresh_cookie(response, tokens.refresh_token)
    return tokens


@router.post("/refresh", response_model=TokenPair)
async def refresh(
    response: Response,
    payload: RefreshRequest | None = None,
    refresh_cookie: str | None = Cookie(None, alias="refresh_token"),
    db: AsyncSession = Depends(get_db),
) -> TokenPair:
    """Refresh access+refresh tokens.

    Prefers the HttpOnly cookie (browser SPA). Falls back to the request body
    for non-browser clients (curl, Swagger, native mobile)."""
    refresh_token = refresh_cookie or (payload.refresh_token if payload else None)
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No refresh token provided",
        )
    tokens = await auth_service.refresh_tokens(db, refresh_token)
    _set_refresh_cookie(response, tokens.refresh_token)
    return tokens


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Log out everywhere — bumps the user's token_version, invalidating all
    existing access + refresh tokens, and clears the refresh cookie."""
    await auth_service.logout_user(db, current_user)
    _clear_refresh_cookie(response)


# --------------------------------------------------------- password management


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    await auth_service.change_password(
        db, current_user, payload.current_password, payload.new_password
    )
    # Invalidate the cookie so the SPA can't keep refreshing with the old token
    # that belongs to the old token_version.
    _clear_refresh_cookie(response)


@router.post("/forgot-password", status_code=status.HTTP_204_NO_CONTENT)
async def forgot_password(
    payload: ForgotPasswordRequest, db: AsyncSession = Depends(get_db)
) -> None:
    await auth_service.request_password_reset(db, payload.email)


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(
    payload: ResetPasswordRequest, db: AsyncSession = Depends(get_db)
) -> None:
    await auth_service.reset_password(db, payload.token, payload.new_password)


# --------------------------------------------------------- email verification


@router.post("/verify-email", response_model=UserRead)
async def verify_email(
    payload: VerifyEmailRequest, db: AsyncSession = Depends(get_db)
) -> User:
    return await auth_service.verify_email(db, payload.token)


@router.post("/resend-verification", status_code=status.HTTP_204_NO_CONTENT)
async def resend_verification(
    payload: ResendVerificationRequest, db: AsyncSession = Depends(get_db)
) -> None:
    await auth_service.resend_verification_email(db, payload.email)


# --------------------------------------------------------- 2FA management


@router.get("/2fa/status", response_model=TwoFactorStatus)
async def twofa_status(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TwoFactorStatus:
    remaining = await twofa_service.count_unused_recovery_codes(db, current_user)
    return TwoFactorStatus(
        enabled=current_user.totp_enabled,
        has_pending_setup=(
            current_user.totp_secret_encrypted is not None and not current_user.totp_enabled
        ),
        recovery_codes_remaining=remaining,
    )


@router.post("/2fa/setup/init", response_model=TwoFactorSetupInitResponse)
async def twofa_setup_init(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TwoFactorSetupInitResponse:
    secret, uri, qr = await twofa_service.init_setup(db, current_user)
    return TwoFactorSetupInitResponse(secret=secret, provisioning_uri=uri, qr_code=qr)


@router.post("/2fa/setup/verify", response_model=TwoFactorVerifySetupResponse)
async def twofa_setup_verify(
    payload: TwoFactorVerifySetupRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TwoFactorVerifySetupResponse:
    codes = await twofa_service.verify_setup(db, current_user, payload.code)
    return TwoFactorVerifySetupResponse(recovery_codes=codes)


@router.post("/2fa/disable", status_code=status.HTTP_204_NO_CONTENT)
async def twofa_disable(
    payload: TwoFactorDisableRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    await twofa_service.disable(db, current_user, payload.password, payload.code)


@router.post("/2fa/recovery-codes/regenerate", response_model=TwoFactorVerifySetupResponse)
async def twofa_regenerate_recovery(
    payload: TwoFactorRegenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TwoFactorVerifySetupResponse:
    codes = await twofa_service.regenerate_recovery_codes(
        db, current_user, payload.password, payload.code
    )
    return TwoFactorVerifySetupResponse(recovery_codes=codes)
