"""Open-Meteo clients against recorded responses (respx)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, date, datetime

import httpx
import pytest
import respx

from saans_core.clients.openmeteo_air import AIR_QUALITY_URL, OpenMeteoAirClient
from saans_core.clients.openmeteo_weather import (
    ARCHIVE_URL,
    FORECAST_URL,
    OpenMeteoWeatherClient,
)
from tests.conftest import FAST_RETRY, load_json

LAHORE = (31.5204, 74.3587)


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient() as client:
        yield client


@respx.mock
async def test_air_range_parses_recorded_response(http: httpx.AsyncClient) -> None:
    route = respx.get(AIR_QUALITY_URL).respond(json=load_json("openmeteo_air_range.json"))
    client = OpenMeteoAirClient(http, FAST_RETRY)

    records = await client.fetch_range(*LAHORE, date(2024, 11, 1), date(2024, 11, 1))

    assert len(records) == 24
    assert records[0].ts == datetime(2024, 11, 1, 0, tzinfo=UTC)
    assert records[0].pm2_5 == load_json("openmeteo_air_range.json")["hourly"]["pm2_5"][0]
    params = route.calls.last.request.url.params
    assert params["start_date"] == "2024-11-01"
    assert params["hourly"] == "pm2_5,pm10"
    assert params["timezone"] == "GMT"


@respx.mock
async def test_air_drops_hours_with_no_values(http: httpx.AsyncClient) -> None:
    payload = load_json("openmeteo_air_range.json")
    payload["hourly"]["pm2_5"][:3] = [None, None, None]
    payload["hourly"]["pm10"][:3] = [None, None, None]
    respx.get(AIR_QUALITY_URL).respond(json=payload)

    records = await OpenMeteoAirClient(http, FAST_RETRY).fetch_range(
        *LAHORE, date(2024, 11, 1), date(2024, 11, 1)
    )

    assert len(records) == 21
    assert records[0].ts.hour == 3


@respx.mock
async def test_air_recent_uses_past_and_forecast_days(http: httpx.AsyncClient) -> None:
    route = respx.get(AIR_QUALITY_URL).respond(json=load_json("openmeteo_air_recent.json"))

    records = await OpenMeteoAirClient(http, FAST_RETRY).fetch_recent(
        *LAHORE, past_days=3, forecast_days=3
    )

    assert len(records) > 100
    assert route.calls.last.request.url.params["past_days"] == "3"


@respx.mock
async def test_retries_transient_errors_then_succeeds(http: httpx.AsyncClient) -> None:
    route = respx.get(AIR_QUALITY_URL).mock(
        side_effect=[
            httpx.Response(503),
            httpx.ConnectTimeout("boom"),
            httpx.Response(200, json=load_json("openmeteo_air_range.json")),
        ]
    )

    records = await OpenMeteoAirClient(http, FAST_RETRY).fetch_range(
        *LAHORE, date(2024, 11, 1), date(2024, 11, 1)
    )

    assert route.call_count == 3
    assert len(records) == 24


@respx.mock
async def test_client_error_is_not_retried(http: httpx.AsyncClient) -> None:
    route = respx.get(AIR_QUALITY_URL).respond(
        400, json={"error": True, "reason": "Parameter 'end_date' is out of allowed range"}
    )

    with pytest.raises(httpx.HTTPStatusError):
        await OpenMeteoAirClient(http, FAST_RETRY).fetch_range(
            *LAHORE, date(2030, 1, 1), date(2030, 1, 2)
        )
    assert route.call_count == 1


@respx.mock
async def test_weather_archive_parses_all_variables(http: httpx.AsyncClient) -> None:
    route = respx.get(ARCHIVE_URL).respond(json=load_json("openmeteo_weather_archive.json"))

    records = await OpenMeteoWeatherClient(http, FAST_RETRY).fetch_archive(
        *LAHORE, date(2024, 11, 1), date(2024, 11, 1)
    )

    assert len(records) == 24
    first = records[0]
    assert first.source == "archive"
    assert first.temperature_2m is not None
    assert first.boundary_layer_height is not None
    assert route.calls.last.request.url.params["wind_speed_unit"] == "ms"


@respx.mock
async def test_weather_forecast_tolerates_missing_boundary_layer(
    http: httpx.AsyncClient,
) -> None:
    payload = load_json("openmeteo_weather_forecast.json")
    del payload["hourly"]["boundary_layer_height"]
    respx.get(FORECAST_URL).respond(json=payload)

    records = await OpenMeteoWeatherClient(http, FAST_RETRY).fetch_forecast(*LAHORE)

    assert records
    assert all(r.boundary_layer_height is None for r in records)
    assert all(r.source == "forecast" for r in records)
