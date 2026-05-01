"""FastAPI dependencies: current user extraction from JWT."""

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import decode_token
from app.db.session import get_db
from app.models.user import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.api_v1_prefix}/auth/login")


def _unauth(detail: str = "Invalid token") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    try:
        payload = decode_token(token, expected_type="access")
    except JWTError:
        raise _unauth()

    user_id = payload.get("sub")
    if not user_id:
        raise _unauth()
    try:
        user = await db.get(User, int(user_id))
    except ValueError:
        raise _unauth()
    if not user:
        raise _unauth()

    # Token version mismatch = token issued before the user invalidated sessions
    # (e.g. by changing password or resetting it). Force a re-login.
    if int(payload.get("ver", 0)) != int(user.token_version or 0):
        raise _unauth("Session revoked — please log in again")

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled",
        )
    return user
