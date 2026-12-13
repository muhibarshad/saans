"""Historical backfill in date chunks. Resumable: finished chunks are skipped on rerun."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import partial

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from saans_core.clients.openaq import SensorInfo
from saans_core.clients.openmeteo_air import CAMS_GLOBAL_START
from saans_core.db import repository as repo
from saans_core.db.session import session_scope
from saans_core.time_utils import HOUR, floor_hour, month_chunks, start_of_day_utc, utc_now
from saans_core.time_utils import date_chunks as split_dates
from saans_pipelines import rows as to_rows
from saans_pipelines.common import CityRef, JobSummary, Sources, run_step

logger = logging.getLogger(__name__)

JOB = "backfill"
DATASETS = frozenset({"cams", "weather", "openaq", "fires"})
FIRE_RADIUS_KM = 150
# Chunks newer than these lags may still change upstream, so they are re-fetched next run.
SETTLE_DAYS = 7
OPENAQ_SETTLE = timedelta(days=3)
FIRMS_SP_LAG_DAYS = 90


@dataclass(frozen=True)
class BackfillOptions:
    since: date
    until: date
    chunk_days: int = 92
    datasets: frozenset[str] = DATASETS
    max_sensors: int | None = None


@dataclass
class _Ctx:
    engine: Engine
    sources: Sources
    opts: BackfillOptions
    now: datetime
    done: set[str]
    summary: JobSummary = field(default_factory=JobSummary)

    def settled(self, chunk_end: date) -> bool:
        return chunk_end <= self.now.date() - timedelta(days=SETTLE_DAYS)

    async def step[T](
        self,
        dataset: str,
        scope: str,
        fetch: Callable[[], Awaitable[T]],
        write: Callable[[Session, T], int],
        *,
        complete: bool,
    ) -> None:
        """Run one chunk unless a previous run already finished it."""
        if scope in self.done:
            self.summary.skipped += 1
            return
        n = await run_step(
            self.engine, job=JOB, scope=scope, fetch=fetch, write=write, complete=complete
        )
        if n is None:
            self.summary.failed.append(scope)
        else:
            self.summary.add(dataset, n)


async def run_backfill(
    engine: Engine,
    sources: Sources,
    cities: list[CityRef],
    opts: BackfillOptions,
    *,
    now: datetime | None = None,
) -> JobSummary:
    ctx = _Ctx(engine, sources, opts, now or utc_now(), repo.completed_scopes(engine, JOB))
    logger.info("Backfill %s..%s for %s", opts.since, opts.until, [c.slug for c in cities])
    for city in cities:
        if "cams" in opts.datasets:
            await _backfill_cams(ctx, city)
        if "weather" in opts.datasets:
            await _backfill_weather(ctx, city)
        if "openaq" in opts.datasets:
            await _backfill_openaq(ctx, city)
        if "fires" in opts.datasets:
            await _backfill_fires(ctx, city)
    return ctx.summary


async def _backfill_cams(ctx: _Ctx, city: CityRef) -> None:
    start = max(ctx.opts.since, CAMS_GLOBAL_START)
    for s, e in split_dates(start, ctx.opts.until, ctx.opts.chunk_days):
        await ctx.step(
            "cams",
            f"cams:{city.slug}:{s}:{e}",
            partial(ctx.sources.air.fetch_range, city.lat, city.lon, s, e),
            lambda session, recs: repo.upsert_cams(session, to_rows.cams_rows(city.id, recs)),
            complete=ctx.settled(e),
        )


async def _backfill_weather(ctx: _Ctx, city: CityRef) -> None:
    end = min(ctx.opts.until, ctx.now.date())  # archive API rejects end_date > today
    for s, e in split_dates(ctx.opts.since, end, ctx.opts.chunk_days):
        await ctx.step(
            "weather",
            f"weather:{city.slug}:{s}:{e}",
            partial(ctx.sources.weather.fetch_archive, city.lat, city.lon, s, e),
            lambda session, recs: repo.upsert_weather(session, to_rows.weather_rows(city.id, recs)),
            complete=ctx.settled(e),
        )


async def _backfill_openaq(ctx: _Ctx, city: CityRef) -> None:
    client = ctx.sources.openaq
    if client is None:
        return
    try:
        sensors = await client.find_pm25_sensors(city.lat, city.lon)
    except Exception:
        logger.exception("OpenAQ sensor discovery failed for %s", city.slug)
        ctx.summary.failed.append(f"openaq-sensors:{city.slug}")
        return
    with session_scope(ctx.engine) as session:
        repo.upsert_sensors(session, to_rows.sensor_rows(city.id, sensors))
    window_start = start_of_day_utc(ctx.opts.since)
    window_end = min(start_of_day_utc(ctx.opts.until + timedelta(days=1)), floor_hour(ctx.now))
    chosen = _select_sensors(sensors, window_start, ctx.opts.max_sensors)
    logger.info("%s: %d PM2.5 sensors found, %d to backfill", city.slug, len(sensors), len(chosen))
    for sensor in chosen:
        await _backfill_sensor(ctx, city, sensor, window_start, window_end)


def _select_sensors(
    sensors: list[SensorInfo], window_start: datetime, limit: int | None
) -> list[SensorInfo]:
    """Sensors that reported at some point inside the window, nearest first."""
    active = [
        s
        for s in sensors
        if s.datetime_first is not None
        and s.datetime_last is not None
        and s.datetime_last >= window_start
    ]
    active.sort(key=lambda s: s.distance_m if s.distance_m is not None else float("inf"))
    return active[:limit] if limit else active


async def _backfill_sensor(
    ctx: _Ctx, city: CityRef, sensor: SensorInfo, window_start: datetime, window_end: datetime
) -> None:
    assert sensor.datetime_first is not None and sensor.datetime_last is not None
    client = ctx.sources.openaq
    assert client is not None
    start = max(window_start, floor_hour(sensor.datetime_first))
    end = min(window_end, floor_hour(sensor.datetime_last) + HOUR)
    for s, e in month_chunks(start, end):
        await ctx.step(
            "openaq",
            f"openaq:{city.slug}:{sensor.sensor_id}:{s:%Y-%m}",
            partial(client.fetch_hours, sensor.sensor_id, s, e),
            lambda session, recs: repo.upsert_ground(
                session, to_rows.ground_rows(city.id, sensor.location_id, recs)
            ),
            complete=e <= ctx.now - OPENAQ_SETTLE,
        )


async def _backfill_fires(ctx: _Ctx, city: CityRef) -> None:
    client = ctx.sources.firms
    if client is None:
        return
    sp_cutoff = ctx.now.date() - timedelta(days=FIRMS_SP_LAG_DAYS)
    for s, e in split_dates(ctx.opts.since, min(ctx.opts.until, ctx.now.date()), 30):
        source = "VIIRS_SNPP_SP" if e < sp_cutoff else "VIIRS_SNPP_NRT"
        await ctx.step(
            "fires",
            f"fires:{city.slug}:{s}:{e}",
            partial(
                client.daily_counts,
                city.lat,
                city.lon,
                s,
                e,
                radius_km=FIRE_RADIUS_KM,
                source=source,
            ),
            partial(_write_fires, city_id=city.id, source=source),
            complete=e < sp_cutoff,
        )


def _write_fires(session: Session, counts: dict[date, int], *, city_id: int, source: str) -> int:
    return repo.upsert_fires(session, to_rows.fire_rows(city_id, counts, FIRE_RADIUS_KM, source))
