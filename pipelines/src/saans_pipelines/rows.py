"""Convert client records into table rows (plain dicts keyed by column name)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict
from datetime import date, datetime
from typing import Any

from saans_core.clients.openaq import GroundRecord, SensorInfo
from saans_core.clients.openmeteo_air import AirRecord
from saans_core.clients.openmeteo_weather import WeatherRecord

Row = dict[str, Any]


def cams_rows(city_id: int, records: Iterable[AirRecord]) -> list[Row]:
    return [
        {
            "city_id": city_id,
            "ts": r.ts,
            "pm2_5": r.pm2_5,
            "pm10": r.pm10,
            "issue_time": None,
            "source": "open-meteo-cams",
        }
        for r in records
    ]


def weather_rows(city_id: int, records: Iterable[WeatherRecord]) -> list[Row]:
    return [{"city_id": city_id, **asdict(r)} for r in records]


def sensor_rows(city_id: int, sensors: Iterable[SensorInfo]) -> list[Row]:
    return [{"city_id": city_id, **asdict(s)} for s in sensors]


def ground_rows(city_id: int, location_id: int, records: Iterable[GroundRecord]) -> list[Row]:
    return [
        {
            "city_id": city_id,
            "sensor_id": r.sensor_id,
            "ts": r.ts,
            "location_id": location_id,
            "pm2_5": r.pm2_5,
            "coverage_pct": r.coverage_pct,
            "source": "openaq",
        }
        for r in records
    ]


def fire_rows(city_id: int, counts: Mapping[date, int], radius_km: int, source: str) -> list[Row]:
    return [
        {"city_id": city_id, "date": d, "count": n, "radius_km": radius_km, "source": source}
        for d, n in sorted(counts.items())
    ]


def in_window(rows: Sequence[Row], start: datetime, end: datetime) -> list[Row]:
    """Keep rows with start <= ts <= end."""
    return [r for r in rows if start <= r["ts"] <= end]
