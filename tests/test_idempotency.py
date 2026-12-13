"""Jobs are idempotent: running them twice never duplicates rows. Needs Postgres."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime

import httpx
import pytest
import respx
from sqlalchemy import Engine, func, select, text

from saans_core.clients.openaq import OPENAQ_BASE_URL
from saans_core.clients.openmeteo_air import AIR_QUALITY_URL
from saans_core.clients.openmeteo_weather import ARCHIVE_URL, FORECAST_URL
from saans_core.db.models import (
    CamsHourly,
    GroundPm25Hourly,
    IngestionRun,
    OpenAQSensor,
    WeatherHourly,
)
from saans_core.db.session import session_scope
from saans_pipelines.backfill import BackfillOptions, run_backfill
from saans_pipelines.collect import run_collect_hourly
from saans_pipelines.common import CityRef, Sources, load_cities
from tests.conftest import load_json

pytestmark = pytest.mark.db

# Inside the recorded fixtures' time range (forecast fixtures span 2026-12-10..15).
NOW = datetime(2026, 12, 13, 9, 30, tzinfo=UTC)
DATA_MODELS = (CamsHourly, WeatherHourly, GroundPm25Hourly, OpenAQSensor)


@pytest.fixture
def mocked_apis() -> Iterator[respx.MockRouter]:
    with respx.mock(assert_all_called=False) as router:
        router.get(AIR_QUALITY_URL, params__contains={"past_days": "3"}).respond(
            json=load_json("openmeteo_air_recent.json")
        )
        router.get(AIR_QUALITY_URL, params__contains={"start_date": "2024-11-01"}).respond(
            json=load_json("openmeteo_air_range.json")
        )
        router.get(FORECAST_URL).respond(json=load_json("openmeteo_weather_forecast.json"))
        router.get(ARCHIVE_URL).respond(json=load_json("openmeteo_weather_archive.json"))
        router.get(f"{OPENAQ_BASE_URL}/locations").respond(json=load_json("openaq_locations.json"))
        router.get(url__regex=rf"{OPENAQ_BASE_URL}/sensors/\d+/hours").respond(
            json=load_json("openaq_hours.json")
        )
        yield router


def _counts(engine: Engine) -> dict[str, int]:
    with session_scope(engine) as session:
        return {
            m.__tablename__: session.scalar(select(func.count()).select_from(m)) or 0
            for m in DATA_MODELS
        }


def _lahore(engine: Engine) -> list[CityRef]:
    return load_cities(engine, ["lahore"])


async def test_collect_hourly_twice_gives_same_row_count(
    db: Engine, sources: Sources, mocked_apis: respx.MockRouter
) -> None:
    first = await run_collect_hourly(db, sources, _lahore(db), now=NOW)
    after_first = _counts(db)
    second = await run_collect_hourly(db, sources, _lahore(db), now=NOW)
    after_second = _counts(db)

    assert first.ok and second.ok
    assert after_first == after_second
    # Window is now-48h .. now+48h, hourly and inclusive: 97 rows.
    assert after_first["cams_hourly"] == 97
    assert after_first["weather_hourly"] == 97
    # Only the one sensor active in the last 3 days is fetched (47 recorded hours).
    assert after_first["ground_pm25_hourly"] == 47
    assert after_first["openaq_sensors"] == 3


async def test_forecast_never_overwrites_archive_weather(
    db: Engine, sources: Sources, mocked_apis: respx.MockRouter
) -> None:
    ts = datetime(2026, 12, 12, 0, tzinfo=UTC)
    with db.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO weather_hourly (city_id, ts, temperature_2m, source)"
                " VALUES (1, :ts, -99, 'archive')"
            ),
            {"ts": ts},
        )

    await run_collect_hourly(db, sources, _lahore(db), now=NOW)

    with session_scope(db) as session:
        row = session.get(WeatherHourly, (1, ts))
        assert row is not None
        assert row.source == "archive"
        assert row.temperature_2m == -99


async def test_backfill_resumes_and_does_not_duplicate(
    db: Engine, sources: Sources, mocked_apis: respx.MockRouter
) -> None:
    opts = BackfillOptions(
        since=date(2024, 11, 1),
        until=date(2024, 11, 1),
        datasets=frozenset({"cams", "weather"}),
    )

    first = await run_backfill(db, sources, _lahore(db), opts, now=NOW)
    counts_first = _counts(db)
    second = await run_backfill(db, sources, _lahore(db), opts, now=NOW)

    assert first.ok and first.rows == {"cams": 24, "weather": 24}
    assert second.skipped == 2  # both settled chunks skipped on rerun
    assert second.rows == {}
    assert _counts(db) == counts_first
    with session_scope(db) as session:
        runs = session.scalar(select(func.count()).select_from(IngestionRun))
    assert runs == 2


async def test_failed_step_is_recorded_and_job_continues(
    db: Engine, sources: Sources, mocked_apis: respx.MockRouter
) -> None:
    mocked_apis.get(FORECAST_URL).respond(400, json={"error": True, "reason": "bad"})

    summary = await run_collect_hourly(db, sources, _lahore(db), now=NOW)

    assert summary.failed == ["weather:lahore"]
    assert summary.rows["cams"] == 97  # other datasets still collected
    with session_scope(db) as session:
        failed = session.scalars(select(IngestionRun).where(IngestionRun.status == "failed")).all()
    assert len(failed) == 1
    assert failed[0].error is not None and "HTTPStatusError" in failed[0].error


def test_http_error_type_is_importable() -> None:
    # Guards the assertion above against httpx renaming the exception.
    assert httpx.HTTPStatusError.__name__ == "HTTPStatusError"
