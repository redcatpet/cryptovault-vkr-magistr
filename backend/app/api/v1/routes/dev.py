"""Dev-only helpers. These endpoints are only mounted when `app_debug=True`
AND `mail_mode=console` so they cannot leak in production."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_db
from app.models.auth import DevMailOutboxEntry

router = APIRouter(prefix="/dev", tags=["dev"])


class DevMailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    to_email: str
    subject: str
    body: str
    link: str | None
    created_at: str | None = None


def _guard() -> None:
    if not settings.app_debug or settings.mail_mode != "console":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not available")


@router.get("/outbox")
async def list_outbox(db: AsyncSession = Depends(get_db)) -> list[dict]:
    _guard()
    result = await db.scalars(
        select(DevMailOutboxEntry).order_by(DevMailOutboxEntry.id.desc()).limit(50)
    )
    items = list(result.all())
    return [
        {
            "id": e.id,
            "to": e.to_email,
            "subject": e.subject,
            "body": e.body,
            "link": e.link,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        }
        for e in items
    ]


@router.get("/outbox/last")
async def last_outbox(
    to: str | None = None, db: AsyncSession = Depends(get_db)
) -> dict | None:
    """Return the most recent email, optionally filtered by `to` address.
    Handy for tests / UI onboarding: read the verification link with one call."""
    _guard()
    stmt = select(DevMailOutboxEntry).order_by(DevMailOutboxEntry.id.desc())
    if to:
        stmt = stmt.where(DevMailOutboxEntry.to_email == to.lower())
    entry = await db.scalar(stmt)
    if not entry:
        return None
    return {
        "id": entry.id,
        "to": entry.to_email,
        "subject": entry.subject,
        "body": entry.body,
        "link": entry.link,
    }
