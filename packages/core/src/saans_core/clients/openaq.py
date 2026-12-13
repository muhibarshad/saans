"""OpenAQ v3 client: PM2.5 sensors near a point, and their hourly averages.

Docs: https://docs.openaq.org
- Auth header `X-API-Key`.
- GET /v3/locations?coordinates=lat,lon&radius=<=25000&parameters_id=2&limit&page
  -> results[].sensors[] (sensor id + parameter), distance, datetimeFirst/Last {utc, local}
- GET /v3/sensors/{id}/hours?datetime_from&datetime_to&limit&page
  -> results[].value, period.datetimeFrom.utc (hour start), coverage.percentCoverage
- Rate limits (free key): 60 req/min and 2,000 req/hour. Headers x-ratelimit-remaining and
  x-ratelimit-reset (seconds). HTTP 429 when exceeded.
Attribution: OpenAQ (openaq.org); individual providers per location licence.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import datetime

import httpx
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from saans_core.clients.base import Params, RetryPolicy, get_with_retry

logger = logging.getLogger(__name__)

OPENAQ_BASE_URL = "https://api.openaq.org/v3"
PM25_PARAMETER_ID = 2
MAX_RADIUS_M = 25_000
PAGE_LIMIT = 1000


class _Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="ignore")


class _Datetime(_Model):
    utc: datetime


class _Parameter(_Model):
    id: int
    name: str


class _Sensor(_Model):
    id: int
    parameter: _Parameter


class _Coordinates(_Model):
    latitude: float
    longitude: float


class _Named(_Model):
    id: int
    name: str | None = None


class Location(_Model):
    id: int
    name: str | None = None
    provider: _Named | None = None
    coordinates: _Coordinates | None = None
    sensors: list[_Sensor] = []
    distance: float | None = None
    datetime_first: _Datetime | None = None
    datetime_last: _Datetime | None = None


class _Period(_Model):
    datetime_from: _Datetime
    datetime_to: _Datetime


class _Coverage(_Model):
    percent_coverage: float | None = None


class HourValue(_Model):
    value: float | None
    period: _Period
    coverage: _Coverage | None = None


class LocationsPage(_Model):
    results: list[Location]


class HoursPage(_Model):
    results: list[HourValue]


@dataclass(frozen=True)
class SensorInfo:
    sensor_id: int
    location_id: int
    location_name: str | None
    provider: str | None
    distance_m: float | None
    lat: float | None
    lon: float | None
    datetime_first: datetime | None
    datetime_last: datetime | None


@dataclass(frozen=True)
class GroundRecord:
    sensor_id: int
    ts: datetime
    pm2_5: float | None
    coverage_pct: float | None


class RateLimiter:
    """Spaces requests and pauses when the server says the window is nearly used up."""

    def __init__(self, min_interval_s: float = 1.05) -> None:
        self._min_interval_s = min_interval_s
        self._last = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            delay = self._last + self._min_interval_s - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
            self._last = time.monotonic()

    async def observe(self, headers: httpx.Headers) -> None:
        remaining = _int_header(headers, "x-ratelimit-remaining")
        reset = _int_header(headers, "x-ratelimit-reset")
        if remaining is not None and reset is not None and remaining <= 1:
            logger.info("OpenAQ rate limit nearly reached; sleeping %ss", reset + 1)
            await asyncio.sleep(reset + 1)


def _int_header(headers: httpx.Headers, name: str) -> int | None:
    value = headers.get(name)
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


class OpenAQClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        api_key: str,
        *,
        retry: RetryPolicy | None = None,
        limiter: RateLimiter | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("OPENAQ_API_KEY is required")
        self._http = http
        self._headers = {"X-API-Key": api_key, "Accept": "application/json"}
        self._retry = retry or RetryPolicy()
        self._limiter = limiter or RateLimiter()

    async def find_pm25_sensors(
        self, lat: float, lon: float, radius_m: int = MAX_RADIUS_M
    ) -> list[SensorInfo]:
        """All PM2.5 sensors at locations within `radius_m` (max 25 km) of the point."""
        if not 0 < radius_m <= MAX_RADIUS_M:
            raise ValueError(f"radius_m must be in (0, {MAX_RADIUS_M}]")
        params: dict[str, str | int | float] = {
            "coordinates": f"{lat:.4f},{lon:.4f}",
            "radius": radius_m,
            "parameters_id": PM25_PARAMETER_ID,
            "limit": PAGE_LIMIT,
        }
        sensors: list[SensorInfo] = []
        page = 1
        while True:
            data = await self._get("/locations", {**params, "page": page})
            locations = LocationsPage.model_validate(data).results
            sensors.extend(s for loc in locations for s in _pm25_sensors(loc))
            if len(locations) < PAGE_LIMIT:
                return sensors
            page += 1

    async def fetch_hours(
        self, sensor_id: int, start: datetime, end: datetime
    ) -> list[GroundRecord]:
        """Hourly averages for hours starting in [start, end) (UTC)."""
        params: dict[str, str | int | float] = {
            "datetime_from": _iso(start),
            "datetime_to": _iso(end),
            "limit": PAGE_LIMIT,
        }
        records: list[GroundRecord] = []
        page = 1
        while True:
            data = await self._get(f"/sensors/{sensor_id}/hours", {**params, "page": page})
            hours = HoursPage.model_validate(data).results
            records.extend(_to_record(sensor_id, h) for h in hours)
            if len(hours) < PAGE_LIMIT:
                break
            page += 1
        return [r for r in records if start <= r.ts < end]

    async def _get(self, path: str, params: Params) -> object:
        await self._limiter.wait()
        response = await get_with_retry(
            self._http,
            OPENAQ_BASE_URL + path,
            params=params,
            headers=self._headers,
            retry=self._retry,
        )
        await self._limiter.observe(response.headers)
        return response.json()


def _iso(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%dT%H:%M:%SZ")


def _pm25_sensors(loc: Location) -> list[SensorInfo]:
    coords = loc.coordinates
    return [
        SensorInfo(
            sensor_id=s.id,
            location_id=loc.id,
            location_name=loc.name,
            provider=loc.provider.name if loc.provider else None,
            distance_m=loc.distance,
            lat=coords.latitude if coords else None,
            lon=coords.longitude if coords else None,
            datetime_first=loc.datetime_first.utc if loc.datetime_first else None,
            datetime_last=loc.datetime_last.utc if loc.datetime_last else None,
        )
        for s in loc.sensors
        if s.parameter.id == PM25_PARAMETER_ID
    ]


def _to_record(sensor_id: int, hour: HourValue) -> GroundRecord:
    coverage = hour.coverage.percent_coverage if hour.coverage else None
    return GroundRecord(
        sensor_id=sensor_id,
        ts=hour.period.datetime_from.utc,
        pm2_5=hour.value,
        coverage_pct=coverage,
    )
