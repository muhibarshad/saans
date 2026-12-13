"""Open-Meteo weather clients: Historical (archive) for backfill, Forecast for recent + 48h.

Docs: https://open-meteo.com/en/docs/historical-weather-api , https://open-meteo.com/en/docs
- Archive: https://archive-api.open-meteo.com/v1/archive (start_date/end_date, end <= today)
- Forecast: https://api.open-meteo.com/v1/forecast (past_days / forecast_days)
- We request wind_speed_unit=ms and timezone=GMT. Units: °C, %, hPa, mm, m/s, °, m.
Attribution: Weather data by Open-Meteo.com, CC BY 4.0.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

import httpx
from pydantic import BaseModel

from saans_core.clients.base import Params, RetryPolicy, get_json
from saans_core.time_utils import parse_utc

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

HOURLY_VARS = (
    "temperature_2m",
    "relative_humidity_2m",
    "dew_point_2m",
    "surface_pressure",
    "precipitation",
    "wind_speed_10m",
    "wind_direction_10m",
    "boundary_layer_height",
)

WeatherSource = Literal["archive", "forecast"]


class _WeatherHourly(BaseModel):
    time: list[str]
    temperature_2m: list[float | None]
    relative_humidity_2m: list[float | None]
    dew_point_2m: list[float | None]
    surface_pressure: list[float | None]
    precipitation: list[float | None]
    wind_speed_10m: list[float | None]
    wind_direction_10m: list[float | None]
    boundary_layer_height: list[float | None] | None = None  # not available everywhere


class WeatherResponse(BaseModel):
    latitude: float
    longitude: float
    utc_offset_seconds: int
    hourly: _WeatherHourly


@dataclass(frozen=True)
class WeatherRecord:
    ts: datetime
    temperature_2m: float | None
    relative_humidity_2m: float | None
    dew_point_2m: float | None
    surface_pressure: float | None
    precipitation: float | None
    wind_speed_10m: float | None
    wind_direction_10m: float | None
    boundary_layer_height: float | None
    source: WeatherSource


class OpenMeteoWeatherClient:
    def __init__(self, http: httpx.AsyncClient, retry: RetryPolicy | None = None) -> None:
        self._http = http
        self._retry = retry or RetryPolicy()

    async def fetch_archive(
        self, lat: float, lon: float, start: date, end: date
    ) -> list[WeatherRecord]:
        """Historical hourly weather for the inclusive UTC date range (end must be <= today)."""
        extra = {"start_date": start.isoformat(), "end_date": end.isoformat()}
        return await self._fetch(ARCHIVE_URL, lat, lon, extra, "archive")

    async def fetch_forecast(
        self, lat: float, lon: float, *, past_days: int = 2, forecast_days: int = 3
    ) -> list[WeatherRecord]:
        """Recent past plus forecast hours from the Forecast API."""
        extra = {"past_days": past_days, "forecast_days": forecast_days}
        return await self._fetch(FORECAST_URL, lat, lon, extra, "forecast")

    async def _fetch(
        self, url: str, lat: float, lon: float, extra: Params, source: WeatherSource
    ) -> list[WeatherRecord]:
        params: dict[str, str | int | float] = {
            "latitude": lat,
            "longitude": lon,
            "hourly": ",".join(HOURLY_VARS),
            "timezone": "GMT",
            "wind_speed_unit": "ms",
            **extra,
        }
        payload = await get_json(self._http, url, params=params, retry=self._retry)
        return parse_weather_response(WeatherResponse.model_validate(payload), source)


def parse_weather_response(resp: WeatherResponse, source: WeatherSource) -> list[WeatherRecord]:
    """Flatten column arrays; drop hours where every variable is missing."""
    if resp.utc_offset_seconds != 0:
        raise ValueError("expected UTC timestamps (timezone=GMT)")
    h = resp.hourly
    n = len(h.time)
    blh = h.boundary_layer_height or [None] * n
    columns = (
        h.temperature_2m,
        h.relative_humidity_2m,
        h.dew_point_2m,
        h.surface_pressure,
        h.precipitation,
        h.wind_speed_10m,
        h.wind_direction_10m,
        blh,
    )
    if any(len(col) != n for col in columns):
        raise ValueError("hourly arrays have different lengths")
    records: list[WeatherRecord] = []
    for i, t in enumerate(h.time):
        values = dict(zip(HOURLY_VARS, (col[i] for col in columns), strict=True))
        if all(v is None for v in values.values()):
            continue
        records.append(WeatherRecord(ts=parse_utc(t), source=source, **values))
    return records
