"""Read-only public endpoints under /v1."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Engine

from saans_api import queries
from saans_api.cache import ttl_cache
from saans_api.deps import db_engine
from saans_api.guidance import DISCLAIMER, GUIDANCE, Language, category_from_label
from saans_api.schemas import (
    CityOut,
    CurrentAQI,
    ForecastOut,
    GuidanceOut,
    Health,
    HistoryOut,
    ModelMetricsOut,
)

router = APIRouter(prefix="/v1", tags=["public"])
EngineDep = Annotated[Engine, Depends(db_engine)]
CACHE_S = 300


@router.get("/health", response_model=Health)
def health(engine: EngineDep) -> dict[str, Any]:
    ok = queries.db_ok(engine)
    latest = queries.latest_timestamps(engine) if ok else {}
    return {
        "status": "ok" if ok and latest.get("ground") else "degraded",
        "db_ok": ok,
        "latest_ground_ts": latest.get("ground"),
        "latest_cams_ts": latest.get("cams"),
        "latest_forecast_issue": latest.get("forecast"),
        "champion_model_version": latest.get("champion"),
    }


@router.get("/cities", response_model=list[CityOut])
def cities(engine: EngineDep) -> list[dict[str, Any]]:
    return [
        {
            "slug": c.slug,
            "name": c.name,
            "lat": c.lat,
            "lon": c.lon,
            "timezone": c.timezone,
            "has_forecast": has_fc,
        }
        for c, has_fc in queries.list_cities(engine)
    ]


@ttl_cache(CACHE_S)
def _current(engine: Engine, slug: str) -> dict[str, Any]:
    return queries.current(engine, queries.get_city(engine, slug))


@ttl_cache(CACHE_S)
def _forecast(engine: Engine, slug: str, hours: int) -> dict[str, Any]:
    return queries.latest_forecast(engine, queries.get_city(engine, slug), hours)


@ttl_cache(CACHE_S)
def _history(engine: Engine, slug: str, days: int) -> dict[str, Any]:
    return queries.history(engine, queries.get_city(engine, slug), days)


@ttl_cache(CACHE_S)
def _metrics(engine: Engine, slug: str) -> dict[str, Any]:
    return queries.model_metrics(engine, queries.get_city(engine, slug))


@router.get("/cities/{slug}/current", response_model=CurrentAQI)
def current(slug: str, engine: EngineDep) -> dict[str, Any]:
    return _current(engine, slug.lower())


@router.get("/cities/{slug}/forecast", response_model=ForecastOut)
def forecast(
    slug: str, engine: EngineDep, hours: Annotated[int, Query(ge=1, le=48)] = 48
) -> dict[str, Any]:
    return _forecast(engine, slug.lower(), hours)


@router.get("/cities/{slug}/history", response_model=HistoryOut)
def history(
    slug: str, engine: EngineDep, days: Annotated[int, Query(ge=1, le=30)] = 7
) -> dict[str, Any]:
    return _history(engine, slug.lower(), days)


@router.get("/model/metrics", response_model=ModelMetricsOut)
def model_metrics(engine: EngineDep, city: str = "lahore") -> dict[str, Any]:
    return _metrics(engine, city.lower())


@router.get("/guidance", response_model=GuidanceOut)
def guidance(
    category: str, language: Annotated[str, Query(pattern="^(en|ur)$")] = "en"
) -> dict[str, Any]:
    """Fixed, rule-based health guidance for an AQI category (all groups)."""
    try:
        cat = category_from_label(category)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    lang: Language = "ur" if language == "ur" else "en"
    return {
        "category": cat.label,
        "language": lang,
        "groups": {g.value: text for g, text in GUIDANCE[lang][cat].items()},
        "disclaimer": DISCLAIMER[lang],
    }
