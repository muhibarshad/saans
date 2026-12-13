"""Data-quality report: hourly coverage, gaps, PM2.5 outliers and usable OpenAQ sensors."""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement, Engine, Select, and_, func, or_, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from saans_core.db.models import (
    Base,
    CamsHourly,
    FireCountDaily,
    GroundPm25Hourly,
    OpenAQSensor,
    WeatherHourly,
)
from saans_core.db.session import session_scope
from saans_core.time_utils import HOUR
from saans_pipelines.common import CityRef

PM_MIN, PM_MAX = 0.0, 1000.0
USABLE_MIN_HOURS = 720  # ~30 days of valid hourly values
USABLE_MAX_OUTLIER_FRAC = 0.01


@dataclass(frozen=True)
class Gap:
    start: datetime  # first missing hour
    hours: int


@dataclass(frozen=True)
class SeriesQuality:
    name: str
    expected_hours: int
    present_hours: int
    first_ts: datetime | None
    last_ts: datetime | None
    gap_count: int
    longest_gap: Gap | None
    outliers: int

    @property
    def coverage_pct(self) -> float:
        return 100.0 * self.present_hours / self.expected_hours if self.expected_hours else 0.0

    @property
    def own_span_coverage_pct(self) -> float:
        """Coverage between this series' own first and last timestamp."""
        if self.first_ts is None or self.last_ts is None:
            return 0.0
        span = int((self.last_ts - self.first_ts) / HOUR) + 1
        return 100.0 * self.present_hours / span


@dataclass(frozen=True)
class SensorStats:
    sensor_id: int
    location_name: str | None
    provider: str | None
    distance_m: float | None
    valid_hours: int
    outliers: int
    first_ts: datetime | None
    last_ts: datetime | None

    @property
    def usable(self) -> bool:
        total = self.valid_hours + self.outliers
        frac = self.outliers / total if total else 1.0
        return self.valid_hours >= USABLE_MIN_HOURS and frac <= USABLE_MAX_OUTLIER_FRAC


@dataclass(frozen=True)
class CityQuality:
    city: CityRef
    start: datetime
    end: datetime
    cams: SeriesQuality
    weather: SeriesQuality
    ground: SeriesQuality
    sensors_discovered: int
    sensors: list[SensorStats]
    fire_days: int

    @property
    def usable_sensors(self) -> list[SensorStats]:
        return [s for s in self.sensors if s.usable]


def build_report(
    engine: Engine, cities: Sequence[CityRef], start: datetime, end: datetime
) -> list[CityQuality]:
    """Quality stats over the hourly window [start, end) for each city."""
    with session_scope(engine) as session:
        return [_city_quality(session, c, start, end) for c in cities]


def _city_quality(session: Session, city: CityRef, start: datetime, end: datetime) -> CityQuality:
    expected = int((end - start) / HOUR)
    cams_valid = CamsHourly.pm2_5.between(PM_MIN, PM_MAX)
    cams_bad = or_(CamsHourly.pm2_5 < PM_MIN, CamsHourly.pm2_5 > PM_MAX)
    ground_valid = GroundPm25Hourly.pm2_5.between(PM_MIN, PM_MAX)
    ground_bad = or_(GroundPm25Hourly.pm2_5 < PM_MIN, GroundPm25Hourly.pm2_5 > PM_MAX)

    def window(ts_col: InstrumentedAttribute[datetime]) -> ColumnElement[bool]:
        return and_(ts_col >= start, ts_col < end)

    cams = _series(
        session,
        "CAMS pm2_5",
        expected,
        select(CamsHourly.ts).where(
            CamsHourly.city_id == city.id, cams_valid, window(CamsHourly.ts)
        ),
        _count(session, CamsHourly, CamsHourly.city_id == city.id, cams_bad, window(CamsHourly.ts)),
    )
    weather = _series(
        session,
        "Weather",
        expected,
        select(WeatherHourly.ts).where(
            WeatherHourly.city_id == city.id,
            WeatherHourly.temperature_2m.is_not(None),
            window(WeatherHourly.ts),
        ),
        0,
    )
    ground = _series(
        session,
        "Ground pm2_5 (any sensor)",
        expected,
        select(GroundPm25Hourly.ts)
        .where(GroundPm25Hourly.city_id == city.id, ground_valid, window(GroundPm25Hourly.ts))
        .distinct(),
        _count(
            session,
            GroundPm25Hourly,
            GroundPm25Hourly.city_id == city.id,
            ground_bad,
            window(GroundPm25Hourly.ts),
        ),
    )
    discovered = session.scalar(
        select(func.count()).select_from(OpenAQSensor).where(OpenAQSensor.city_id == city.id)
    )
    fire_days = session.scalar(
        select(func.count()).select_from(FireCountDaily).where(FireCountDaily.city_id == city.id)
    )
    return CityQuality(
        city=city,
        start=start,
        end=end,
        cams=cams,
        weather=weather,
        ground=ground,
        sensors_discovered=discovered or 0,
        sensors=_sensor_stats(session, city.id, start, end),
        fire_days=fire_days or 0,
    )


def _count(session: Session, model: type[Base], *conds: ColumnElement[bool]) -> int:
    stmt = select(func.count()).select_from(model).where(*conds)
    return session.scalar(stmt) or 0


def _series(
    session: Session, name: str, expected: int, ts_query: Select[datetime], outliers: int
) -> SeriesQuality:
    stamps = sorted(set(session.scalars(ts_query)))
    gaps = find_gaps(stamps)
    longest = max(gaps, key=lambda g: g.hours) if gaps else None
    return SeriesQuality(
        name=name,
        expected_hours=expected,
        present_hours=len(stamps),
        first_ts=stamps[0] if stamps else None,
        last_ts=stamps[-1] if stamps else None,
        gap_count=len(gaps),
        longest_gap=longest,
        outliers=outliers,
    )


def find_gaps(stamps: Sequence[datetime]) -> list[Gap]:
    """Missing-hour runs between consecutive (sorted, hourly) timestamps."""
    gaps: list[Gap] = []
    for prev, cur in itertools.pairwise(stamps):
        missing = int((cur - prev) / HOUR) - 1
        if missing > 0:
            gaps.append(Gap(start=prev + HOUR, hours=missing))
    return gaps


def _sensor_stats(
    session: Session, city_id: int, start: datetime, end: datetime
) -> list[SensorStats]:
    g = GroundPm25Hourly
    valid = func.count().filter(g.pm2_5.between(PM_MIN, PM_MAX))
    bad = func.count().filter(or_(g.pm2_5 < PM_MIN, g.pm2_5 > PM_MAX))
    stmt = (
        select(
            g.sensor_id,
            OpenAQSensor.location_name,
            OpenAQSensor.provider,
            OpenAQSensor.distance_m,
            valid,
            bad,
            func.min(g.ts),
            func.max(g.ts),
        )
        .join(
            OpenAQSensor,
            and_(OpenAQSensor.city_id == g.city_id, OpenAQSensor.sensor_id == g.sensor_id),
            isouter=True,
        )
        .where(g.city_id == city_id, g.ts >= start, g.ts < end)
        .group_by(
            g.sensor_id, OpenAQSensor.location_name, OpenAQSensor.provider, OpenAQSensor.distance_m
        )
        .order_by(valid.desc())
    )
    return [
        SensorStats(
            sensor_id=row[0],
            location_name=row[1],
            provider=row[2],
            distance_m=row[3],
            valid_hours=row[4],
            outliers=row[5],
            first_ts=row[6],
            last_ts=row[7],
        )
        for row in session.execute(stmt)
    ]
