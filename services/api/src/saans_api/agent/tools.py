"""Agent tools. Every number the agent may say comes from one of these functions.

Tools never raise: on failure they return {"error": "data unavailable", ...} so the agent
can tell the user honestly instead of guessing.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Engine

from saans_api import queries
from saans_api.guidance import Group, Language, category_from_label, guidance_with_disclaimer
from saans_core.time_utils import DISPLAY_TZ, utc_now

logger = logging.getLogger(__name__)

UNAVAILABLE = "data unavailable"


@dataclass
class AgentDeps:
    engine: Engine
    default_city: str = "lahore"
    reply_language: str = "English"
    tool_outputs: list[Any] = field(default_factory=list)  # for the grounding check


def _pkt(ts: datetime) -> str:
    """e.g. 'Sat 13 Dec, 10 PM PKT' (12-hour clock, as people say it)."""
    return ts.astimezone(DISPLAY_TZ).strftime("%a %d %b, %-I %p PKT")


def _record(deps: AgentDeps, value: dict[str, Any]) -> dict[str, Any]:
    deps.tool_outputs.append(value)
    return value


def list_cities(deps: AgentDeps) -> dict[str, Any]:
    try:
        rows = queries.list_cities(deps.engine)
    except Exception:
        logger.exception("list_cities failed")
        return _record(deps, {"error": UNAVAILABLE})
    return _record(
        deps, {"cities": [{"slug": c.slug, "name": c.name, "has_forecast": f} for c, f in rows]}
    )


def get_current_aqi(deps: AgentDeps, city: str) -> dict[str, Any]:
    try:
        c = queries.get_city(deps.engine, city)
        cur = queries.current(deps.engine, c)
    except Exception as exc:
        logger.info("get_current_aqi(%s) failed: %s", city, exc)
        return _record(deps, {"error": UNAVAILABLE, "city": city})
    cur["observed_at"] = _pkt(cur["observed_at"])
    return _record(deps, cur)


def get_forecast(deps: AgentDeps, city: str, hours: int = 24) -> dict[str, Any]:
    """Hourly for the first 12 h, then every 3 h, to keep the prompt small."""
    hours = max(1, min(int(hours), 48))
    try:
        c = queries.get_city(deps.engine, city)
        fc = queries.latest_forecast(deps.engine, c, hours)
    except Exception as exc:
        logger.info("get_forecast(%s) failed: %s", city, exc)
        return _record(deps, {"error": UNAVAILABLE, "city": city})
    rows = [_hour_row(h) for i, h in enumerate(fc["hours"]) if i < 12 or i % 3 == 0]
    return _record(
        deps, {"city": c.slug, "issued": _pkt(fc["issue_time"]), "unit": "µg/m³", "hours": rows}
    )


def _hour_row(h: dict[str, Any]) -> dict[str, Any]:
    lo, hi = round(h["p10"] or h["pm25"]), round(h["p90"] or h["pm25"])
    return {
        "time": _pkt(h["ts"]),
        "pm25": round(h["pm25"]),
        "range_p10_p90": [lo, hi],
        "aqi": h["aqi"],
        "category": h["category"],
        "line": f"{_pkt(h['ts'])}: PM2.5 {lo}–{hi} µg/m³ (AQI {h['aqi']}, {h['category']})",
    }


def _day_filter(hours: list[dict[str, Any]], day: str) -> list[dict[str, Any]]:
    """Keep hours on 'today' or 'tomorrow' (PKT calendar day); 'any' keeps all."""
    if day not in ("today", "tomorrow"):
        return hours
    target = utc_now().astimezone(DISPLAY_TZ).date() + timedelta(days=day == "tomorrow")
    return [h for h in hours if h["ts"].astimezone(DISPLAY_TZ).date() == target]


def get_best_time_window(
    deps: AgentDeps, city: str, activity: str = "outdoor activity", day: str = "any"
) -> dict[str, Any]:
    """Cleanest 3 h window (lowest mean forecast PM2.5) on `day` (today/tomorrow/any)."""
    try:
        c = queries.get_city(deps.engine, city)
        hours = _day_filter(queries.latest_forecast(deps.engine, c, 48)["hours"], day)
    except Exception as exc:
        logger.info("get_best_time_window(%s) failed: %s", city, exc)
        return _record(deps, {"error": UNAVAILABLE, "city": city})
    if not hours:
        return _record(deps, {"error": UNAVAILABLE, "city": city, "day": day})
    best = best_window(hours)
    window = hours[best[0] : best[0] + best[1]]
    pm = sum(h["pm25"] for h in window) / len(window)
    worst = max(window, key=lambda h: h["aqi"])
    lo = round(min(h["p10"] or h["pm25"] for h in window))
    hi = round(max(h["p90"] or h["pm25"] for h in window))
    start, end = _pkt(window[0]["ts"]), _pkt(window[-1]["ts"] + timedelta(hours=1))
    return _record(
        deps,
        {
            "city": c.slug,
            "activity": activity,
            "day": day,
            "start": start,
            "end": end,
            "mean_pm25": round(pm),
            "range_p10_p90": [lo, hi],
            "aqi": worst["aqi"],
            "category": worst["category"],
            "line": f"{start} – {end}: PM2.5 {lo}–{hi} µg/m³ ({worst['category']})",
        },
    )


def best_window(hours: list[dict[str, Any]], length: int = 3) -> tuple[int, int]:
    """(start index, length) of the `length`-hour window with the lowest mean PM2.5."""
    length = max(1, min(length, len(hours)))
    means = [
        sum(h["pm25"] for h in hours[i : i + length]) / length
        for i in range(len(hours) - length + 1)
    ]
    return min(range(len(means)), key=means.__getitem__), length


def get_health_guidance(
    deps: AgentDeps, category: str, group: str = "general", language: str = "en"
) -> dict[str, Any]:
    try:
        cat = category_from_label(category)
        grp = Group(group) if group in {g.value for g in Group} else Group.GENERAL
        lang: Language = "ur" if language == "ur" else "en"
        text = guidance_with_disclaimer(cat, grp, lang)
    except ValueError:
        return _record(deps, {"error": f"unknown category {category!r}"})
    return _record(deps, {"category": cat.label, "group": grp.value, "guidance": text})


_ROMAN_URDU = re.compile(
    r"\b(hai|hain|kya|kab|kaise|kaisi|kitni|kitna|mein|main|karun|karon|kal|aaj|abhi|hawa|"
    r"nahi|nahin|bahar|bachay|bachon|acha|theek|ho|hogi|hoga|kar|sakta|sakti|ka|ki|ke)\b",
    re.IGNORECASE,
)


def detect_language(text: str) -> str:
    """'Urdu (Nastaliq script)', 'Roman Urdu' or 'English' from the user's message."""
    if re.search(r"[\u0600-\u06FF]", text):
        return "Urdu (Nastaliq script)"
    words = re.findall(r"[A-Za-z']+", text)
    hits = len(_ROMAN_URDU.findall(text))
    return "Roman Urdu" if words and hits / len(words) >= 0.25 else "English"
