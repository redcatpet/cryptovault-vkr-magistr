"""Email delivery service with a dev-mode console/outbox fallback.

Public contract (`send(...)`) is stable; callers never branch on settings.
"""

from __future__ import annotations

import html
from email.message import EmailMessage
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.core.config import settings
from app.core.logging import get_logger
from app.models.auth import DevMailOutboxEntry

logger = get_logger(__name__)


async def _send_smtp(to: str, subject: str, body: str, html_body: str | None = None) -> None:  # pragma: no cover
    import aiosmtplib

    msg = EmailMessage()
    msg["From"] = settings.mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    async for attempt in AsyncRetrying(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5, min=0.5, max=4),
        retry=retry_if_exception_type(Exception),
        reraise=True,
    ):
        with attempt:
            await aiosmtplib.send(
                msg,
                hostname=settings.mail_smtp_host,
                port=settings.mail_smtp_port,
                username=settings.mail_smtp_user or None,
                password=settings.mail_smtp_password or None,
                use_tls=settings.mail_smtp_tls,
                start_tls=settings.mail_smtp_starttls,
            )


async def send(
    db: AsyncSession,
    to: str,
    subject: str,
    body: str,
    link: Optional[str] = None,
    html_body: Optional[str] = None,
) -> None:
    """Send an email. In dev mode it is also persisted to the dev_outbox table."""
    if settings.mail_mode == "smtp":
        try:
            await _send_smtp(to, subject, body, html_body or _default_html(body, link))
            logger.info("mail.sent", to=to, subject=subject)
        except Exception as exc:
            logger.warning("mail.smtp_failed", to=to, error=str(exc))
            raise
        return

    # Console / dev mode — log and persist.
    logger.info("mail.console", to=to, subject=subject, link=link)
    try:
        text = (
            "\n" + "=" * 70
            + f"\nMail | To: {to}"
            + f"\n     | Subject: {subject}"
            + (f"\n     | Link: {link}" if link else "")
            + "\n" + "-" * 70 + "\n" + body + "\n" + "=" * 70 + "\n"
        )
        print(text, flush=True)
    except UnicodeEncodeError:  # pragma: no cover
        pass

    entry = DevMailOutboxEntry(
        to_email=to,
        subject=subject,
        body=body,
        link=link,
        delivered=True,
    )
    db.add(entry)
    await db.commit()


# -------------------- HTML wrapping --------------------


def _default_html(body: str, link: str | None) -> str:
    """Wrap a plain-text body in a minimal HTML template with a CTA button.
    Reduces spam-folder rates (many MTAs down-rank plain-text-only mail)."""
    escaped_body = html.escape(body).replace("\n", "<br>")
    cta = ""
    if link:
        cta = (
            f'<p style="margin:24px 0;text-align:center">'
            f'<a href="{html.escape(link)}" '
            f'style="background:#2763e3;color:#fff;padding:12px 22px;'
            f'border-radius:10px;text-decoration:none;display:inline-block;font-weight:600">'
            f'Открыть CryptoVault</a></p>'
        )
    return (
        '<!DOCTYPE html><html><body style="font-family:Arial,sans-serif;'
        'background:#f5f7fa;padding:24px;color:#1f2937">'
        '<div style="max-width:560px;margin:0 auto;background:#fff;'
        'border-radius:12px;padding:28px;box-shadow:0 2px 12px rgba(0,0,0,0.05)">'
        '<h2 style="margin-top:0">CryptoVault</h2>'
        f'<div style="font-size:14px;line-height:1.6">{escaped_body}</div>'
        f'{cta}'
        '<p style="font-size:12px;color:#6b7280;margin-top:32px">'
        'Платформа управления криптовалютными активами</p>'
        '</div></body></html>'
    )


# -------------------- Convenience builders --------------------


def _build_body(greeting: str, action_text: str, link: str, expiry_text: str) -> str:
    return (
        f"{greeting},\n\n"
        f"{action_text}\n\n"
        f"{link}\n\n"
        f"{expiry_text}\n\n"
        "Если вы не запрашивали это действие, просто проигнорируйте письмо.\n\n"
        "— Команда CryptoVault\n"
    )


def build_verification_email(full_name: str | None, link: str, ttl_hours: int) -> tuple[str, str]:
    greeting = f"Здравствуйте, {full_name}" if full_name else "Здравствуйте"
    body = _build_body(
        greeting,
        "Чтобы активировать аккаунт на платформе CryptoVault, перейдите по ссылке ниже:",
        link,
        f"Ссылка действительна {ttl_hours} часов.",
    )
    return "Подтвердите email · CryptoVault", body


def build_password_reset_email(full_name: str | None, link: str, ttl_minutes: int) -> tuple[str, str]:
    greeting = f"Здравствуйте, {full_name}" if full_name else "Здравствуйте"
    body = _build_body(
        greeting,
        "Для сброса пароля в аккаунте CryptoVault перейдите по ссылке ниже:",
        link,
        f"Ссылка действительна {ttl_minutes} минут. После сброса действующие сессии будут завершены.",
    )
    return "Сброс пароля · CryptoVault", body
