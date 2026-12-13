"""Initial schema: cities, weather, CAMS, OpenAQ ground PM2.5, fires, ingestion runs.

Revision ID: 0001
Revises:
Create Date: 2026-12-13
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# City centres (WGS84). Kept inline so this migration never depends on app code.
CITIES = [
    {"id": 1, "name": "Lahore", "slug": "lahore", "lat": 31.5204, "lon": 74.3587},
    {"id": 2, "name": "Faisalabad", "slug": "faisalabad", "lat": 31.4504, "lon": 73.1350},
    {"id": 3, "name": "Multan", "slug": "multan", "lat": 30.1575, "lon": 71.5249},
    {"id": 4, "name": "Gujranwala", "slug": "gujranwala", "lat": 32.1877, "lon": 74.1945},
    {"id": 5, "name": "Rawalpindi", "slug": "rawalpindi", "lat": 33.5651, "lon": 73.0169},
    {"id": 6, "name": "Islamabad", "slug": "islamabad", "lat": 33.6844, "lon": 73.0479},
]


def _ts(name: str, **kw: bool) -> sa.Column[sa.DateTime]:
    return sa.Column(name, sa.DateTime(timezone=True), **kw)


def _fetched_at() -> sa.Column[sa.DateTime]:
    return sa.Column(
        "fetched_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


def _city_id(table: str) -> sa.Column[sa.Integer]:
    fk = sa.ForeignKey("cities.id", ondelete="CASCADE", name=f"fk_{table}_city_id_cities")
    return sa.Column("city_id", sa.Integer(), fk, nullable=False)


def upgrade() -> None:
    cities = op.create_table(
        "cities",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("slug", sa.String(64), nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_cities"),
        sa.UniqueConstraint("name", name="uq_cities_name"),
        sa.UniqueConstraint("slug", name="uq_cities_slug"),
    )

    op.create_table(
        "weather_hourly",
        _city_id("weather_hourly"),
        _ts("ts", nullable=False),
        sa.Column("temperature_2m", sa.Float()),
        sa.Column("relative_humidity_2m", sa.Float()),
        sa.Column("dew_point_2m", sa.Float()),
        sa.Column("surface_pressure", sa.Float()),
        sa.Column("precipitation", sa.Float()),
        sa.Column("wind_speed_10m", sa.Float()),
        sa.Column("wind_direction_10m", sa.Float()),
        sa.Column("boundary_layer_height", sa.Float()),
        sa.Column("source", sa.String(16), nullable=False),
        _fetched_at(),
        sa.PrimaryKeyConstraint("city_id", "ts", name="pk_weather_hourly"),
    )

    op.create_table(
        "cams_hourly",
        _city_id("cams_hourly"),
        _ts("ts", nullable=False),
        sa.Column("pm2_5", sa.Float()),
        sa.Column("pm10", sa.Float()),
        _ts("issue_time"),
        sa.Column("source", sa.String(32), nullable=False),
        _fetched_at(),
        sa.PrimaryKeyConstraint("city_id", "ts", name="pk_cams_hourly"),
    )

    op.create_table(
        "openaq_sensors",
        _city_id("openaq_sensors"),
        sa.Column("sensor_id", sa.BigInteger(), nullable=False),
        sa.Column("location_id", sa.BigInteger(), nullable=False),
        sa.Column("location_name", sa.String(256)),
        sa.Column("provider", sa.String(128)),
        sa.Column("distance_m", sa.Float()),
        sa.Column("lat", sa.Float()),
        sa.Column("lon", sa.Float()),
        _ts("datetime_first"),
        _ts("datetime_last"),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("city_id", "sensor_id", name="pk_openaq_sensors"),
    )

    op.create_table(
        "ground_pm25_hourly",
        _city_id("ground_pm25_hourly"),
        sa.Column("sensor_id", sa.BigInteger(), nullable=False),
        _ts("ts", nullable=False),
        sa.Column("location_id", sa.BigInteger(), nullable=False),
        sa.Column("pm2_5", sa.Float()),
        sa.Column("coverage_pct", sa.Float()),
        sa.Column("source", sa.String(16), nullable=False),
        _fetched_at(),
        sa.PrimaryKeyConstraint("city_id", "sensor_id", "ts", name="pk_ground_pm25_hourly"),
    )
    op.create_index("ix_ground_pm25_hourly_city_ts", "ground_pm25_hourly", ["city_id", "ts"])

    op.create_table(
        "fire_counts_daily",
        _city_id("fire_counts_daily"),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("radius_km", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        _fetched_at(),
        sa.PrimaryKeyConstraint("city_id", "date", name="pk_fire_counts_daily"),
    )

    op.create_table(
        "ingestion_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job", sa.String(64), nullable=False),
        sa.Column("scope", sa.String(128)),
        sa.Column(
            "started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        _ts("finished_at"),
        sa.Column("rows", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("error", sa.Text()),
        sa.PrimaryKeyConstraint("id", name="pk_ingestion_runs"),
    )
    op.create_index("ix_ingestion_runs_job_scope", "ingestion_runs", ["job", "scope"])

    op.bulk_insert(cities, [{**c, "timezone": "Asia/Karachi"} for c in CITIES])
    op.execute(
        "SELECT setval(pg_get_serial_sequence('cities', 'id'), (SELECT max(id) FROM cities))"
    )


def downgrade() -> None:
    op.drop_index("ix_ingestion_runs_job_scope", table_name="ingestion_runs")
    op.drop_table("ingestion_runs")
    op.drop_table("fire_counts_daily")
    op.drop_index("ix_ground_pm25_hourly_city_ts", table_name="ground_pm25_hourly")
    op.drop_table("ground_pm25_hourly")
    op.drop_table("openaq_sensors")
    op.drop_table("cams_hourly")
    op.drop_table("weather_hourly")
    op.drop_table("cities")
