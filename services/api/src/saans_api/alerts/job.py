"""Hourly alert job and 7 AM (PKT) morning digest.

For each confirmed email subscriber and each push subscriber: if the latest forecast for
the next 24 h reaches their AQI threshold and they got no alert in the last 12 h, send one
alert with the peak time, the P10–P90 range and one line of guidance. Every send attempt
is written to alert_log.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Engine, delete, func, select

from saans_api.alerts.email import build_message, render, send
from saans_api.alerts.push import send_push
from saans_api.alerts.tokens import make_token
from saans_api.guidance import CATEGORY_NAMES_UR, DISCLAIMER, Language, one_liner
from saans_core.db.models import (
    AlertLog,
    City,
    EmailSubscription,
    Forecast,
    PushSubscription,
)
from saans_core.db.session import session_scope
from saans_core.settings import Settings
from saans_core.time_utils import DISPLAY_TZ, floor_hour, utc_now
from saans_ml.aqi import Category, pm25_category

logger = logging.getLogger(__name__)

COOLDOWN = timedelta(hours=12)
LOOKAHEAD_H = 24
DIGEST_HOUR_PKT = 7

# EPA category colours (background, text) for emails.
COLORS = {
    Category.GOOD: ("#00e400", "#0b3d0b"),
    Category.MODERATE: ("#ffff00", "#3d3d00"),
    Category.USG: ("#ff7e00", "#3d1f00"),
    Category.UNHEALTHY: ("#ff0000", "#ffffff"),
    Category.VERY_UNHEALTHY: ("#8f3f97", "#ffffff"),
    Category.HAZARDOUS: ("#7e0023", "#ffffff"),
}


@dataclass(frozen=True)
class Peak:
    city_id: int
    city_name: str
    ts: datetime
    pm25: float
    p10: float
    p90: float
    aqi: int
    category: Category
    hours: list[dict[str, Any]]


def city_peaks(engine: Engine, now: datetime) -> dict[int, Peak]:
    """Worst forecast hour in the next 24 h from each city's latest issue."""
    peaks: dict[int, Peak] = {}
    with session_scope(engine) as s:
        latest = dict(
            s.execute(
                select(Forecast.city_id, func.max(Forecast.issue_time)).group_by(Forecast.city_id)
            ).all()
        )
        names = dict(s.execute(select(City.id, City.name)).all())
        for city_id, issue in latest.items():
            rows = s.scalars(
                select(Forecast)
                .where(
                    Forecast.city_id == city_id,
                    Forecast.issue_time == issue,
                    Forecast.target_ts >= floor_hour(now),
                    Forecast.target_ts < floor_hour(now) + timedelta(hours=LOOKAHEAD_H),
                )
                .order_by(Forecast.target_ts)
            ).all()
            if not rows:
                continue
            worst = max(rows, key=lambda r: r.aqi)
            peaks[city_id] = Peak(
                city_id=city_id,
                city_name=names[city_id],
                ts=worst.target_ts,
                pm25=worst.pm25,
                p10=worst.p10 if worst.p10 is not None else worst.pm25,
                p90=worst.p90 if worst.p90 is not None else worst.pm25,
                aqi=worst.aqi,
                category=pm25_category(worst.pm25),
                hours=[
                    {
                        "time": _pkt(r.target_ts, "%H:%M"),
                        "pm25": round(r.pm25),
                        "p10": round(r.p10 or r.pm25),
                        "p90": round(r.p90 or r.pm25),
                        "aqi": r.aqi,
                    }
                    for r in rows[::3]
                ],
            )
    return peaks


def _pkt(ts: datetime, fmt: str = "%a %d %b, %I %p PKT") -> str:
    return ts.astimezone(DISPLAY_TZ).strftime(fmt)


def _recently_alerted(engine: Engine, channel: str, sub_id: int, now: datetime) -> bool:
    with session_scope(engine) as s:
        return (
            s.scalar(
                select(func.count())
                .select_from(AlertLog)
                .where(
                    AlertLog.channel == channel,
                    AlertLog.subscription_id == sub_id,
                    AlertLog.kind == "alert",
                    AlertLog.status.in_(("sent", "dry-run")),
                    AlertLog.sent_at > now - COOLDOWN,
                )
            )
            or 0
        ) > 0


def _log(engine: Engine, **values: Any) -> None:
    with session_scope(engine) as s:
        s.add(AlertLog(**values))


def email_context(
    settings: Settings, peak: Peak, lang: str, unsubscribe_url: str
) -> dict[str, Any]:
    bg, fg = COLORS[peak.category]
    language: Language = "ur" if lang == "ur" else "en"
    return {
        "city": peak.city_name,
        "aqi": peak.aqi,
        "category": peak.category.label,
        "category_ur": CATEGORY_NAMES_UR[peak.category],
        "pm25": round(peak.pm25),
        "p10": round(peak.p10),
        "p90": round(peak.p90),
        "peak_time": _pkt(peak.ts),
        "advice": one_liner(peak.category, language),
        "disclaimer": DISCLAIMER[language],
        "unsubscribe_url": unsubscribe_url,
        "color": bg,
        "text_color": fg,
        "hours": peak.hours,
    }


def unsubscribe_url(settings: Settings, sub_id: int) -> str:
    token = make_token(settings, "unsubscribe", sub_id)
    return f"{settings.public_api_url}/v1/alerts/unsubscribe?token={token}"


async def run_alerts(
    engine: Engine, settings: Settings, now: datetime | None = None
) -> dict[str, int]:
    now = now or utc_now()
    peaks = city_peaks(engine, now)
    counts = {"email": 0, "webpush": 0, "digest": 0, "skipped": 0}
    with session_scope(engine) as s:
        emails = [
            (e.id, e.email, e.city_id, e.threshold_aqi, e.language, e.daily_digest)
            for e in s.scalars(
                select(EmailSubscription).where(EmailSubscription.confirmed.is_(True))
            )
        ]
        pushes = [
            (p.id, p.endpoint, p.p256dh, p.auth, p.city_id, p.threshold_aqi, p.language)
            for p in s.scalars(select(PushSubscription))
        ]
    digest_hour = now.astimezone(DISPLAY_TZ).hour == DIGEST_HOUR_PKT
    for sub_id, email, city_id, threshold, lang, digest in emails:
        peak = peaks.get(city_id)
        if peak is None:
            continue
        unsub = unsubscribe_url(settings, sub_id)
        ctx = email_context(settings, peak, lang, unsub)
        if peak.aqi >= threshold and not _recently_alerted(engine, "email", sub_id, now):
            subject, text, html = render("alert", lang, ctx)
            res = await send(settings, build_message(settings, email, subject, text, html, unsub))
            _log(engine, channel="email", kind="alert", subscription_id=sub_id, city_id=city_id,
                 peak_ts=peak.ts, peak_pm25=peak.pm25, peak_aqi=peak.aqi, status=res.status,
                 error=res.error)  # fmt: skip
            counts["email"] += 1
        elif digest and digest_hour:
            subject, text, html = render("digest", lang, ctx)
            res = await send(settings, build_message(settings, email, subject, text, html, unsub))
            _log(engine, channel="email", kind="digest", subscription_id=sub_id, city_id=city_id,
                 peak_ts=peak.ts, peak_pm25=peak.pm25, peak_aqi=peak.aqi, status=res.status,
                 error=res.error)  # fmt: skip
            counts["digest"] += 1
        else:
            counts["skipped"] += 1
    for sub_id, endpoint, p256dh, auth, city_id, threshold, lang in pushes:
        peak = peaks.get(city_id)
        if (
            peak is None
            or peak.aqi < threshold
            or _recently_alerted(engine, "webpush", sub_id, now)
        ):
            counts["skipped"] += 1
            continue
        pres = send_push(settings, endpoint, p256dh, auth, push_payload(peak, lang))
        if pres.status == "gone":
            with session_scope(engine) as s:
                s.execute(delete(PushSubscription).where(PushSubscription.id == sub_id))
        _log(engine, channel="webpush", kind="alert", subscription_id=sub_id, city_id=city_id,
             peak_ts=peak.ts, peak_pm25=peak.pm25, peak_aqi=peak.aqi, status=pres.status,
             error=pres.error)  # fmt: skip
        counts["webpush"] += 1
    logger.info("alerts: %s", counts)
    return counts


def push_payload(peak: Peak, lang: str) -> dict[str, Any]:
    if lang == "ur":
        title = f"{peak.city_name}: AQI {peak.aqi} ({CATEGORY_NAMES_UR[peak.category]})"
        body = (
            f"{_pkt(peak.ts)} کے قریب PM2.5 {round(peak.p10)}–{round(peak.p90)}۔ "
            f"{one_liner(peak.category, 'ur')}"
        )
    else:
        title = f"{peak.city_name}: AQI {peak.aqi} ({peak.category.label}) expected"
        body = (
            f"Around {_pkt(peak.ts)}, PM2.5 {round(peak.p10)}–{round(peak.p90)} µg/m³. "
            f"{one_liner(peak.category, 'en')}"
        )
    return {"title": title, "body": body, "url": "/", "tag": f"saans-{peak.city_id}"}
