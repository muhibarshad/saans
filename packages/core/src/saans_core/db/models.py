"""Typed SQLAlchemy 2.0 models.

Every time-series table has a composite primary key ((city_id, ts) plus sensor where
relevant), so all writes are idempotent upserts. All timestamps are UTC (timestamptz).
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {datetime: DateTime(timezone=True)}  # noqa: RUF012


def _city_fk() -> Mapped[int]:
    return mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), primary_key=True)


class City(Base):
    __tablename__ = "cities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Karachi")


class WeatherHourly(Base):
    """Hourly weather. source = 'archive' (reanalysis) or 'forecast' (Forecast API)."""

    __tablename__ = "weather_hourly"

    city_id: Mapped[int] = _city_fk()
    ts: Mapped[datetime] = mapped_column(primary_key=True)
    temperature_2m: Mapped[float | None] = mapped_column(Float)
    relative_humidity_2m: Mapped[float | None] = mapped_column(Float)
    dew_point_2m: Mapped[float | None] = mapped_column(Float)
    surface_pressure: Mapped[float | None] = mapped_column(Float)
    precipitation: Mapped[float | None] = mapped_column(Float)
    wind_speed_10m: Mapped[float | None] = mapped_column(Float)  # m/s
    wind_direction_10m: Mapped[float | None] = mapped_column(Float)  # degrees
    boundary_layer_height: Mapped[float | None] = mapped_column(Float)  # m
    source: Mapped[str] = mapped_column(String(16))
    fetched_at: Mapped[datetime] = mapped_column(server_default=func.now())


class CamsHourly(Base):
    """CAMS global PM forecast via the Open-Meteo Air Quality API.

    Open-Meteo does not expose the CAMS run (issue) time, so `issue_time` stays NULL
    and `fetched_at` records when we pulled the value.
    """

    __tablename__ = "cams_hourly"

    city_id: Mapped[int] = _city_fk()
    ts: Mapped[datetime] = mapped_column(primary_key=True)
    pm2_5: Mapped[float | None] = mapped_column(Float)
    pm10: Mapped[float | None] = mapped_column(Float)
    issue_time: Mapped[datetime | None] = mapped_column()
    source: Mapped[str] = mapped_column(String(32), default="open-meteo-cams")
    fetched_at: Mapped[datetime] = mapped_column(server_default=func.now())


class OpenAQSensor(Base):
    """OpenAQ PM2.5 sensors found within the search radius of a city."""

    __tablename__ = "openaq_sensors"

    city_id: Mapped[int] = _city_fk()
    sensor_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    location_id: Mapped[int] = mapped_column(BigInteger)
    location_name: Mapped[str | None] = mapped_column(String(256))
    provider: Mapped[str | None] = mapped_column(String(128))
    distance_m: Mapped[float | None] = mapped_column(Float)
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    datetime_first: Mapped[datetime | None] = mapped_column()
    datetime_last: Mapped[datetime | None] = mapped_column()
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class GroundPm25Hourly(Base):
    """Measured hourly-average PM2.5 per sensor (ground truth)."""

    __tablename__ = "ground_pm25_hourly"
    __table_args__ = (Index("ix_ground_pm25_hourly_city_ts", "city_id", "ts"),)

    city_id: Mapped[int] = _city_fk()
    sensor_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ts: Mapped[datetime] = mapped_column(primary_key=True)
    location_id: Mapped[int] = mapped_column(BigInteger)
    pm2_5: Mapped[float | None] = mapped_column(Float)
    coverage_pct: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(16), default="openaq")
    fetched_at: Mapped[datetime] = mapped_column(server_default=func.now())


class FireCountDaily(Base):
    """Number of NASA FIRMS fire hotspots within `radius_km` of the city on a UTC day."""

    __tablename__ = "fire_counts_daily"

    city_id: Mapped[int] = _city_fk()
    day: Mapped[date] = mapped_column("date", Date, primary_key=True)
    count: Mapped[int] = mapped_column(Integer)
    radius_km: Mapped[int] = mapped_column(Integer, default=150)
    source: Mapped[str] = mapped_column(String(32))
    fetched_at: Mapped[datetime] = mapped_column(server_default=func.now())


class IngestionRun(Base):
    """One unit of ingestion work. `scope` identifies a chunk so backfills can resume."""

    __tablename__ = "ingestion_runs"
    __table_args__ = (Index("ix_ingestion_runs_job_scope", "job", "scope"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job: Mapped[str] = mapped_column(String(64))
    scope: Mapped[str | None] = mapped_column(String(128))
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column()
    rows: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="running")
    error: Mapped[str | None] = mapped_column(Text)
