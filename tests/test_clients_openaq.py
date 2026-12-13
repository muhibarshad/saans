"""OpenAQ v3 client against recorded responses (respx)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
import respx

from saans_core.clients import openaq as openaq_mod
from saans_core.clients.openaq import OPENAQ_BASE_URL, OpenAQClient, RateLimiter
from tests.conftest import FAST_RETRY, load_json

LOCATIONS_URL = f"{OPENAQ_BASE_URL}/locations"
HOURS_URL = f"{OPENAQ_BASE_URL}/sensors/14671504/hours"


@pytest.fixture
async def client() -> AsyncIterator[OpenAQClient]:
    async with httpx.AsyncClient() as http:
        yield OpenAQClient(
            http, "test-key", retry=FAST_RETRY, limiter=RateLimiter(min_interval_s=0)
        )


@respx.mock
async def test_find_pm25_sensors(client: OpenAQClient) -> None:
    route = respx.get(LOCATIONS_URL).respond(json=load_json("openaq_locations.json"))

    sensors = await client.find_pm25_sensors(31.5204, 74.3587)

    by_id = {s.sensor_id: s for s in sensors}
    assert {25135, 14671504} <= set(by_id)
    embassy = by_id[25135]
    assert embassy.location_id == 8664
    assert embassy.datetime_first == datetime(2019, 5, 22, 22, tzinfo=UTC)
    request = route.calls.last.request
    assert request.headers["X-API-Key"] == "test-key"
    assert request.url.params["coordinates"] == "31.5204,74.3587"
    assert request.url.params["radius"] == "25000"
    assert request.url.params["parameters_id"] == "2"


async def test_radius_above_25km_is_rejected(client: OpenAQClient) -> None:
    with pytest.raises(ValueError, match="radius_m"):
        await client.find_pm25_sensors(31.5, 74.3, radius_m=50_000)


@respx.mock
async def test_fetch_hours_uses_period_start_as_ts(client: OpenAQClient) -> None:
    payload = load_json("openaq_hours.json")
    route = respx.get(HOURS_URL).respond(json=payload)
    start = datetime(2026, 12, 11, 9, tzinfo=UTC)
    end = datetime(2026, 12, 13, 10, tzinfo=UTC)

    records = await client.fetch_hours(14671504, start, end)

    assert len(records) == len(payload["results"])
    assert records[0].ts == start
    assert records[0].pm2_5 == payload["results"][0]["value"]
    assert route.calls.last.request.url.params["datetime_from"] == "2026-12-11T09:00:00Z"


@respx.mock
async def test_fetch_hours_paginates(client: OpenAQClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(openaq_mod, "PAGE_LIMIT", 20)
    results: list[dict[str, Any]] = load_json("openaq_hours.json")["results"]

    def page(request: httpx.Request) -> httpx.Response:
        n = int(request.url.params["page"])
        return httpx.Response(200, json={"meta": {}, "results": results[(n - 1) * 20 : n * 20]})

    route = respx.get(HOURS_URL).mock(side_effect=page)
    start = datetime(2026, 12, 11, 9, tzinfo=UTC)

    records = await client.fetch_hours(14671504, start, datetime(2026, 12, 13, 10, tzinfo=UTC))

    assert route.call_count == 3  # 20 + 20 + 7
    assert len(records) == len(results)


@respx.mock
async def test_rate_limited_request_is_retried(client: OpenAQClient) -> None:
    route = respx.get(LOCATIONS_URL).mock(
        side_effect=[
            httpx.Response(429, json={"message": "Too many requests"}),
            httpx.Response(200, json=load_json("openaq_locations.json")),
        ]
    )

    sensors = await client.find_pm25_sensors(31.5204, 74.3587)

    assert route.call_count == 2
    assert sensors


async def test_limiter_pauses_when_quota_nearly_used(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        slept.append(seconds)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    limiter = RateLimiter(min_interval_s=0)

    await limiter.observe(httpx.Headers({"x-ratelimit-remaining": "30", "x-ratelimit-reset": "9"}))
    await limiter.observe(httpx.Headers({"x-ratelimit-remaining": "1", "x-ratelimit-reset": "9"}))

    assert slept == [10]


def test_missing_api_key_is_rejected() -> None:
    with pytest.raises(ValueError, match="OPENAQ_API_KEY"):
        OpenAQClient(httpx.AsyncClient(), "")
