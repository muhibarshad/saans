"""Typed SQLAlchemy 2.0 models.

Every time-series table has a composite primary key ((city_id, ts) plus sensor where
relevant), so all writes are idempotent upserts. All timestamps are UTC (timestamptz).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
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


class ModelVersion(Base):
    """A trained model for one city + horizon. One champion per (city, horizon)."""

    __tablename__ = "model_versions"
    __table_args__ = (UniqueConstraint("city_id", "version", "horizon"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"))
    version: Mapped[str] = mapped_column(String(64))
    horizon: Mapped[int] = mapped_column(Integer)
    model_name: Mapped[str] = mapped_column(String(64))
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB)
    artifact_path: Mapped[str] = mapped_column(String(512))
    is_champion: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Forecast(Base):
    """Hourly PM2.5 forecast issued at `issue_time` for `target_ts` (= issue + horizon - 1h)."""

    __tablename__ = "forecasts"
    __table_args__ = (Index("ix_forecasts_city_target", "city_id", "target_ts"),)

    city_id: Mapped[int] = _city_fk()
    issue_time: Mapped[datetime] = mapped_column(primary_key=True)
    horizon: Mapped[int] = mapped_column(Integer, primary_key=True)
    target_ts: Mapped[datetime] = mapped_column()
    pm25: Mapped[float] = mapped_column(Float)
    p10: Mapped[float | None] = mapped_column(Float)
    p90: Mapped[float | None] = mapped_column(Float)
    aqi: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(48))
    model_version: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class EmailSubscription(Base):
    """Email alert subscription. Nothing is sent until `confirmed` (double opt-in)."""

    __tablename__ = "email_subscriptions"
    __table_args__ = (UniqueConstraint("email", "city_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320))
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"))
    threshold_aqi: Mapped[int] = mapped_column(Integer, default=151)
    language: Mapped[str] = mapped_column(String(2), default="en")
    daily_digest: Mapped[bool] = mapped_column(Boolean, default=False)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    confirmed_at: Mapped[datetime | None] = mapped_column()


class PushSubscription(Base):
    """Browser Web Push subscription (endpoint + keys from PushManager.subscribe)."""

    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    endpoint: Mapped[str] = mapped_column(Text, unique=True)
    p256dh: Mapped[str] = mapped_column(String(256))
    auth: Mapped[str] = mapped_column(String(128))
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"))
    threshold_aqi: Mapped[int] = mapped_column(Integer, default=151)
    language: Mapped[str] = mapped_column(String(2), default="en")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AlertLog(Base):
    """Every alert/digest/confirmation/test we tried to send."""

    __tablename__ = "alert_log"
    __table_args__ = (
        Index("ix_alert_log_channel_sub_sent", "channel", "subscription_id", "sent_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    channel: Mapped[str] = mapped_column(String(16))  # email | webpush
    kind: Mapped[str] = mapped_column(String(16))  # alert | digest | confirm | test
    subscription_id: Mapped[int] = mapped_column(Integer)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"))
    sent_at: Mapped[datetime] = mapped_column(server_default=func.now())
    peak_ts: Mapped[datetime | None] = mapped_column()
    peak_pm25: Mapped[float | None] = mapped_column(Float)
    peak_aqi: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16))  # sent | dry-run | failed | gone
    error: Mapped[str | None] = mapped_column(Text)
