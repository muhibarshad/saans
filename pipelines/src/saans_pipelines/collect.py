"""Hourly collection: last 48 h + next 48 h of CAMS and weather, recent ground PM2.5, fires."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from saans_core.clients.openaq import GroundRecord, SensorInfo
from saans_core.db import repository as repo
from saans_core.time_utils import HOUR, floor_hour, utc_now
from saans_pipelines import rows as to_rows
from saans_pipelines.common import CityRef, JobSummary, Sources, run_step

logger = logging.getLogger(__name__)

JOB = "collect-hourly"
FIRE_RADIUS_KM = 150
ACTIVE_SENSOR_MAX_AGE = timedelta(days=3)


@dataclass(frozen=True)
class CollectWindow:
    now: datetime
    past: timedelta = timedelta(hours=48)
    ahead: timedelta = timedelta(hours=48)

    @property
    def start(self) -> datetime:
        return floor_hour(self.now) - self.past

    @property
    def end(self) -> datetime:
        return floor_hour(self.now) + self.ahead

    @property
    def api_past_days(self) -> int:
        return self.past.days + 1  # Open-Meteo counts whole days back from 00:00 UTC today

    @property
    def api_forecast_days(self) -> int:
        return self.ahead.days + 1


async def run_collect_hourly(
    engine: Engine,
    sources: Sources,
    cities: list[CityRef],
    *,
    now: datetime | None = None,
) -> JobSummary:
    window = CollectWindow(now=now or utc_now())
    summary = JobSummary()
    logger.info("Collecting %s .. %s", window.start.isoformat(), window.end.isoformat())
    for city in cities:
        await _collect_city(engine, sources, city, window, summary)
    return summary


async def _record[T](
    engine: Engine,
    summary: JobSummary,
    dataset: str,
    scope: str,
    fetch: Callable[[], Awaitable[T]],
    write: Callable[[Session, T], int],
) -> None:
    n = await run_step(engine, job=JOB, scope=scope, fetch=fetch, write=write)
    if n is None:
        summary.failed.append(scope)
    else:
        summary.add(dataset, n)


async def _collect_city(
    engine: Engine, sources: Sources, city: CityRef, w: CollectWindow, summary: JobSummary
) -> None:
    await _record(
        engine,
        summary,
        "cams",
        f"cams:{city.slug}",
        lambda: sources.air.fetch_recent(
            city.lat, city.lon, past_days=w.api_past_days, forecast_days=w.api_forecast_days
        ),
        lambda s, recs: repo.upsert_cams(
            s, to_rows.in_window(to_rows.cams_rows(city.id, recs), w.start, w.end)
        ),
    )
    await _record(
        engine,
        summary,
        "weather",
        f"weather:{city.slug}",
        lambda: sources.weather.fetch_forecast(
            city.lat, city.lon, past_days=w.api_past_days, forecast_days=w.api_forecast_days
        ),
        lambda s, recs: repo.upsert_weather(
            s, to_rows.in_window(to_rows.weather_rows(city.id, recs), w.start, w.end)
        ),
    )
    if sources.openaq is not None:
        await _collect_openaq(engine, sources, city, w, summary)
    if sources.firms is not None:
        await _collect_fires(engine, sources, city, w, summary)


async def _collect_openaq(
    engine: Engine, sources: Sources, city: CityRef, w: CollectWindow, summary: JobSummary
) -> None:
    client = sources.openaq
    assert client is not None
    found: list[SensorInfo] = []

    async def discover() -> list[SensorInfo]:
        found.extend(await client.find_pm25_sensors(city.lat, city.lon))
        return found

    await _record(
        engine,
        summary,
        "openaq_sensors",
        f"openaq-sensors:{city.slug}",
        discover,
        lambda s, sensors: repo.upsert_sensors(s, to_rows.sensor_rows(city.id, sensors)),
    )
    start, end = w.start, floor_hour(w.now) + HOUR
    active = [
        x
        for x in found
        if x.datetime_last is not None and x.datetime_last >= w.now - ACTIVE_SENSOR_MAX_AGE
    ]
    logger.info("%s: %d active PM2.5 sensors", city.slug, len(active))
    for sensor in active:
        await _record(
            engine,
            summary,
            "openaq",
            f"openaq:{city.slug}:{sensor.sensor_id}",
            partial(client.fetch_hours, sensor.sensor_id, start, end),
            partial(_write_ground, city_id=city.id, location_id=sensor.location_id),
        )


async def _collect_fires(
    engine: Engine, sources: Sources, city: CityRef, w: CollectWindow, summary: JobSummary
) -> None:
    client = sources.firms
    assert client is not None
    today = w.now.date()
    await _record(
        engine,
        summary,
        "fires",
        f"fires:{city.slug}",
        lambda: client.daily_counts(
            city.lat, city.lon, today - timedelta(days=1), today, radius_km=FIRE_RADIUS_KM
        ),
        lambda s, counts: repo.upsert_fires(
            s, to_rows.fire_rows(city.id, counts, FIRE_RADIUS_KM, "VIIRS_SNPP_NRT")
        ),
    )


def _write_ground(
    session: Session, recs: list[GroundRecord], *, city_id: int, location_id: int
) -> int:
    return repo.upsert_ground(session, to_rows.ground_rows(city_id, location_id, recs))
