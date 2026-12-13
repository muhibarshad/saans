"""Bilingual email (Jinja2 HTML + text) sent over SMTP with aiosmtplib.

Without SMTP_HOST the message is written to services/api/outbox/*.eml (dry run), so the
whole flow can be tested locally without an email account.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Literal

import aiosmtplib
from jinja2 import Environment, PackageLoader, select_autoescape

from saans_core.settings import Settings

logger = logging.getLogger(__name__)

OUTBOX = Path(__file__).resolve().parents[3] / "outbox"
Kind = Literal["confirm", "alert", "digest"]

_env = Environment(
    loader=PackageLoader("saans_api.alerts", "templates"),
    autoescape=select_autoescape(["html"]),
    trim_blocks=True,
    lstrip_blocks=True,
)

SUBJECTS = {
    ("confirm", "en"): "Confirm your Saans air-quality alerts",
    ("confirm", "ur"): "سانس ایئر کوالٹی الرٹس کی تصدیق کریں",
    ("alert", "en"): "Saans alert: {city} air expected to reach AQI {aqi} ({category})",
    ("alert", "ur"): "سانس الرٹ: {city} میں ہوا کا معیار AQI {aqi} تک پہنچنے کا امکان",
    ("digest", "en"): "Saans morning update for {city}: today's peak AQI {aqi}",
    ("digest", "ur"): "سانس صبح کی رپورٹ ({city}): آج زیادہ سے زیادہ AQI {aqi}",
}


@dataclass(frozen=True)
class SendResult:
    status: Literal["sent", "dry-run", "failed"]
    error: str | None = None


def render(kind: Kind, language: str, context: dict[str, Any]) -> tuple[str, str, str]:
    """Return (subject, text, html)."""
    lang = "ur" if language == "ur" else "en"
    subject = SUBJECTS[(kind, lang)].format(**context)
    text = _env.get_template(f"{kind}.txt.j2").render(lang=lang, **context)
    html = _env.get_template(f"{kind}.html.j2").render(lang=lang, **context)
    return subject, text, html


def build_message(
    settings: Settings, to: str, subject: str, text: str, html: str, unsubscribe_url: str | None
) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = settings.alert_from_email or "Saans <alerts@saans.local>"
    msg["To"] = to
    msg["Subject"] = subject
    if unsubscribe_url:
        msg["List-Unsubscribe"] = f"<{unsubscribe_url}>"
        msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    return msg


async def send(settings: Settings, msg: EmailMessage) -> SendResult:
    if not settings.smtp_host:
        OUTBOX.mkdir(parents=True, exist_ok=True)
        safe_to = re.sub(r"[^\w.@-]", "_", str(msg["To"]))
        path = OUTBOX / f"{datetime.now(UTC):%Y%m%dT%H%M%S%f}_{safe_to}.eml"
        path.write_bytes(bytes(msg))
        logger.info("SMTP not configured; wrote %s", path.name)
        return SendResult("dry-run")
    try:
        await aiosmtplib.send(
            msg,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_user,
            password=settings.smtp_password.get_secret_value() if settings.smtp_password else None,
            start_tls=settings.smtp_starttls,
            timeout=30,
        )
    except (aiosmtplib.SMTPException, OSError) as exc:
        logger.warning("email to %s failed: %s", msg["To"], exc)
        return SendResult("failed", str(exc)[:500])
    return SendResult("sent")
