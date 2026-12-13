"""NASA FIRMS area API client: daily fire-hotspot counts around a city.

Docs: https://firms.modaps.eosdis.nasa.gov/api/area/
- GET /api/area/csv/{MAP_KEY}/{SOURCE}/{west,south,east,north}/{DAY_RANGE}/{YYYY-MM-DD}
  returns CSV for [date, date + DAY_RANGE - 1]; DAY_RANGE is 1..5.
- Sources used: VIIRS_SNPP_NRT (recent) and VIIRS_SNPP_SP (standard, for history).
- Limit: 5000 transactions per 10 minutes per MAP_KEY.
The CSV header includes `latitude`, `longitude` and `acq_date`; other columns are ignored.
Attribution: NASA FIRMS (LANCE / EOSDIS).
"""

from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass
from datetime import date, timedelta

import httpx

from saans_core.clients.base import RetryPolicy, get_with_retry

FIRMS_AREA_URL = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"
MAX_DAY_RANGE = 5
EARTH_RADIUS_KM = 6371.0
KM_PER_DEG_LAT = 111.32


class FirmsError(RuntimeError):
    """FIRMS answered with a non-CSV message (e.g. invalid MAP_KEY or quota exceeded)."""


@dataclass(frozen=True)
class FirePoint:
    lat: float
    lon: float
    acq_date: date


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def bbox_around(lat: float, lon: float, radius_km: float) -> tuple[float, float, float, float]:
    """(west, south, east, north) box that contains the circle."""
    dlat = radius_km / KM_PER_DEG_LAT
    dlon = radius_km / (KM_PER_DEG_LAT * math.cos(math.radians(lat)))
    return (lon - dlon, lat - dlat, lon + dlon, lat + dlat)


def parse_firms_csv(text: str) -> list[FirePoint]:
    stripped = text.strip()
    if not stripped:
        return []
    reader = csv.DictReader(io.StringIO(stripped))
    fields = reader.fieldnames or []
    if not {"latitude", "longitude", "acq_date"} <= set(fields):
        raise FirmsError(f"Unexpected FIRMS response: {stripped[:200]}")
    return [
        FirePoint(
            lat=float(row["latitude"]),
            lon=float(row["longitude"]),
            acq_date=date.fromisoformat(row["acq_date"]),
        )
        for row in reader
    ]


class FirmsClient:
    def __init__(
        self, http: httpx.AsyncClient, map_key: str, retry: RetryPolicy | None = None
    ) -> None:
        if not map_key:
            raise ValueError("FIRMS_MAP_KEY is required")
        self._http = http
        self._key = map_key
        self._retry = retry or RetryPolicy()

    async def fetch_points(
        self,
        bbox: tuple[float, float, float, float],
        start: date,
        day_range: int,
        source: str = "VIIRS_SNPP_NRT",
    ) -> list[FirePoint]:
        if not 1 <= day_range <= MAX_DAY_RANGE:
            raise ValueError(f"day_range must be 1..{MAX_DAY_RANGE}")
        area = ",".join(f"{v:.4f}" for v in bbox)
        url = f"{FIRMS_AREA_URL}/{self._key}/{source}/{area}/{day_range}/{start.isoformat()}"
        response = await get_with_retry(self._http, url, retry=self._retry)
        return parse_firms_csv(response.text)

    async def daily_counts(
        self,
        lat: float,
        lon: float,
        start: date,
        end: date,
        *,
        radius_km: float = 150.0,
        source: str = "VIIRS_SNPP_NRT",
    ) -> dict[date, int]:
        """Fire counts within `radius_km` for every UTC day in [start, end] (zeros included)."""
        bbox = bbox_around(lat, lon, radius_km)
        counts = {start + timedelta(days=i): 0 for i in range((end - start).days + 1)}
        cursor = start
        while cursor <= end:
            span = min(MAX_DAY_RANGE, (end - cursor).days + 1)
            for p in await self.fetch_points(bbox, cursor, span, source):
                in_range = p.acq_date in counts
                if in_range and haversine_km(lat, lon, p.lat, p.lon) <= radius_km:
                    counts[p.acq_date] += 1
            cursor += timedelta(days=span)
        return counts
