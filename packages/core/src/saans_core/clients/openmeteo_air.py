"""Open-Meteo Air Quality API client (CAMS global PM2.5 / PM10).

Docs: https://open-meteo.com/en/docs/air-quality-api
- Endpoint: https://air-quality-api.open-meteo.com/v1/air-quality
- Hourly vars `pm2_5`, `pm10` (µg/m³). Range via start_date/end_date (YYYY-MM-DD) or
  past_days/forecast_days. We request timezone=GMT so `hourly.time` is naive UTC.
- Global CAMS data for Pakistan begins 2022-08-04 (earlier hours come back as null).
Attribution: CAMS (Copernicus Atmosphere Monitoring Service) via Open-Meteo, CC BY 4.0.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

import httpx
from pydantic import BaseModel, model_validator

from saans_core.clients.base import Params, RetryPolicy, get_json
from saans_core.time_utils import parse_utc

AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
CAMS_GLOBAL_START = date(2022, 8, 4)


class _AirHourly(BaseModel):
    time: list[str]
    pm2_5: list[float | None]
    pm10: list[float | None]

    @model_validator(mode="after")
    def _same_length(self) -> _AirHourly:
        if not len(self.time) == len(self.pm2_5) == len(self.pm10):
            raise ValueError("hourly arrays have different lengths")
        return self


class AirQualityResponse(BaseModel):
    latitude: float
    longitude: float
    utc_offset_seconds: int
    hourly: _AirHourly


@dataclass(frozen=True)
class AirRecord:
    ts: datetime
    pm2_5: float | None
    pm10: float | None


class OpenMeteoAirClient:
    def __init__(self, http: httpx.AsyncClient, retry: RetryPolicy | None = None) -> None:
        self._http = http
        self._retry = retry or RetryPolicy()

    async def fetch_range(self, lat: float, lon: float, start: date, end: date) -> list[AirRecord]:
        """Hourly PM for the inclusive UTC date range [start, end]."""
        extra = {"start_date": start.isoformat(), "end_date": end.isoformat()}
        return await self._fetch(lat, lon, extra)

    async def fetch_recent(
        self, lat: float, lon: float, *, past_days: int = 2, forecast_days: int = 3
    ) -> list[AirRecord]:
        """Recent analysis plus forecast, from 00:00 UTC `past_days` ago."""
        extra = {"past_days": past_days, "forecast_days": forecast_days}
        return await self._fetch(lat, lon, extra)

    async def _fetch(self, lat: float, lon: float, extra: Params) -> list[AirRecord]:
        params: dict[str, str | int | float] = {
            "latitude": lat,
            "longitude": lon,
            "hourly": "pm2_5,pm10",
            "timezone": "GMT",
            "domains": "cams_global",
            **extra,
        }
        payload = await get_json(self._http, AIR_QUALITY_URL, params=params, retry=self._retry)
        return parse_air_response(AirQualityResponse.model_validate(payload))


def parse_air_response(resp: AirQualityResponse) -> list[AirRecord]:
    """Flatten the column arrays and drop hours where both values are missing."""
    if resp.utc_offset_seconds != 0:
        raise ValueError("expected UTC timestamps (timezone=GMT)")
    h = resp.hourly
    records = [
        AirRecord(ts=parse_utc(t), pm2_5=p25, pm10=p10)
        for t, p25, p10 in zip(h.time, h.pm2_5, h.pm10, strict=True)
    ]
    return [r for r in records if r.pm2_5 is not None or r.pm10 is not None]
