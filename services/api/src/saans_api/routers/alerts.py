"""Alert subscriptions: email (double opt-in) and Web Push."""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import Engine, delete, select

from saans_api import queries
from saans_api.alerts.email import build_message, render, send
from saans_api.alerts.job import unsubscribe_url
from saans_api.alerts.push import send_push
from saans_api.alerts.tokens import (
    CONFIRM_MAX_AGE_S,
    InvalidTokenError,
    make_token,
    read_token,
)
from saans_api.deps import app_settings, db_engine
from saans_api.guidance import DISCLAIMER
from saans_api.ratelimit import limiter
from saans_api.schemas import SubscribeIn, SubscribeOut, TestPushIn
from saans_core.db.models import AlertLog, EmailSubscription, PushSubscription
from saans_core.db.session import session_scope
from saans_core.settings import Settings
from saans_core.time_utils import utc_now

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/alerts", tags=["alerts"])
EngineDep = Annotated[Engine, Depends(db_engine)]
SettingsDep = Annotated[Settings, Depends(app_settings)]


def _page(title: str, body: str) -> HTMLResponse:
    html = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{title}</title></head>"
        "<body style='font-family:system-ui;max-width:520px;margin:48px auto;padding:0 16px'>"
        f"<h2>{title}</h2><p>{body}</p></body></html>"
    )
    return HTMLResponse(html)


@router.get("/vapid-public-key")
def vapid_public_key(settings: SettingsDep) -> dict[str, str | None]:
    return {"public_key": settings.vapid_public_key}


@router.post("/subscribe", response_model=SubscribeOut)
@limiter.limit("5/minute")
async def subscribe(
    request: Request, body: SubscribeIn, engine: EngineDep, settings: SettingsDep
) -> SubscribeOut:
    city = queries.get_city(engine, body.city)
    if body.channel == "email":
        if body.email is None:
            raise HTTPException(422, "email is required for the email channel")
        sub_id = _upsert_email(engine, body, city.id)
        await _send_confirmation(engine, settings, sub_id, str(body.email), city, body)
        return SubscribeOut(
            status="confirmation_sent",
            message="Check your inbox and click the confirmation link.",
        )
    if body.subscription is None:
        raise HTTPException(422, "subscription is required for the webpush channel")
    _upsert_push(engine, body, city.id)
    return SubscribeOut(status="subscribed", message="Notifications are on for this browser.")


def _upsert_email(engine: Engine, body: SubscribeIn, city_id: int) -> int:
    email = str(body.email).strip().lower()
    with session_scope(engine) as s:
        sub = s.scalar(
            select(EmailSubscription).where(
                EmailSubscription.email == email, EmailSubscription.city_id == city_id
            )
        )
        if sub is None:
            sub = EmailSubscription(email=email, city_id=city_id, confirmed=False)
            s.add(sub)
        sub.threshold_aqi = body.threshold_aqi
        sub.language = body.language
        sub.daily_digest = body.daily_digest
        s.flush()
        return sub.id


def _upsert_push(engine: Engine, body: SubscribeIn, city_id: int) -> None:
    assert body.subscription is not None
    endpoint = str(body.subscription.endpoint)
    with session_scope(engine) as s:
        sub = s.scalar(select(PushSubscription).where(PushSubscription.endpoint == endpoint))
        if sub is None:
            sub = PushSubscription(endpoint=endpoint)
            s.add(sub)
        sub.p256dh = body.subscription.keys.p256dh
        sub.auth = body.subscription.keys.auth
        sub.city_id = city_id
        sub.threshold_aqi = body.threshold_aqi
        sub.language = body.language


async def _send_confirmation(
    engine: Engine,
    settings: Settings,
    sub_id: int,
    email: str,
    city: queries.CityRow,
    body: SubscribeIn,
) -> None:
    token = make_token(settings, "confirm", sub_id)
    ctx = {
        "city": city.name,
        "threshold": body.threshold_aqi,
        "confirm_url": f"{settings.public_api_url}/v1/alerts/confirm?token={token}",
        "disclaimer": DISCLAIMER[body.language],
        "unsubscribe_url": None,
    }
    subject, text, html = render("confirm", body.language, ctx)
    res = await send(settings, build_message(settings, email, subject, text, html, None))
    with session_scope(engine) as s:
        s.add(
            AlertLog(
                channel="email",
                kind="confirm",
                subscription_id=sub_id,
                city_id=city.id,
                status=res.status,
                error=res.error,
            )
        )


@router.get("/confirm", response_class=HTMLResponse)
def confirm(token: str, engine: EngineDep, settings: SettingsDep) -> HTMLResponse:
    try:
        sub_id = read_token(settings, "confirm", token, max_age=CONFIRM_MAX_AGE_S)
    except InvalidTokenError:
        return _page(
            "Link expired", "This confirmation link is invalid or expired. Subscribe again."
        )
    with session_scope(engine) as s:
        sub = s.get(EmailSubscription, sub_id)
        if sub is None:
            return _page("Not found", "This subscription no longer exists.")
        sub.confirmed = True
        sub.confirmed_at = utc_now()
    return _page(
        "Alerts confirmed ✓", "You will get an email when the air is forecast to turn bad."
    )


def _unsubscribe(engine: Engine, settings: Settings, token: str) -> bool:
    try:
        sub_id = read_token(settings, "unsubscribe", token)
    except InvalidTokenError:
        return False
    with session_scope(engine) as s:
        s.execute(delete(EmailSubscription).where(EmailSubscription.id == sub_id))
    return True


@router.get("/unsubscribe", response_class=HTMLResponse)
def unsubscribe(token: str, engine: EngineDep, settings: SettingsDep) -> HTMLResponse:
    if not _unsubscribe(engine, settings, token):
        return _page("Invalid link", "This unsubscribe link is not valid.")
    return _page("Unsubscribed", "You will not receive Saans alerts any more.")


@router.post("/unsubscribe")
def unsubscribe_one_click(token: str, engine: EngineDep, settings: SettingsDep) -> dict[str, bool]:
    """RFC 8058 one-click unsubscribe (List-Unsubscribe-Post)."""
    return {"ok": _unsubscribe(engine, settings, token)}


@router.post("/push/unsubscribe")
def push_unsubscribe(body: TestPushIn, engine: EngineDep) -> dict[str, bool]:
    with session_scope(engine) as s:
        s.execute(delete(PushSubscription).where(PushSubscription.endpoint == str(body.endpoint)))
    return {"ok": True}


@router.post("/test-push")
@limiter.limit("3/minute")
def test_push(
    request: Request, body: TestPushIn, engine: EngineDep, settings: SettingsDep
) -> dict[str, str]:
    with session_scope(engine) as s:
        sub = s.scalar(
            select(PushSubscription).where(PushSubscription.endpoint == str(body.endpoint))
        )
        if sub is None:
            raise HTTPException(404, "subscription not found; enable notifications first")
        info = (sub.id, sub.endpoint, sub.p256dh, sub.auth, sub.city_id, sub.language)
    sub_id, endpoint, p256dh, auth, city_id, lang = info
    payload = {
        "title": "Saans ✓" if lang == "en" else "سانس ✓",
        "body": "Test notification: alerts are working."
        if lang == "en"
        else "آزمائشی اطلاع: الرٹس کام کر رہے ہیں۔",
        "url": "/alerts",
    }
    res = send_push(settings, endpoint, p256dh, auth, payload)
    with session_scope(engine) as s:
        if res.status == "gone":
            s.execute(delete(PushSubscription).where(PushSubscription.id == sub_id))
        s.add(AlertLog(channel="webpush", kind="test", subscription_id=sub_id, city_id=city_id,
                       status=res.status, error=res.error))  # fmt: skip
    return {"status": res.status}


__all__ = ["router", "unsubscribe_url"]
