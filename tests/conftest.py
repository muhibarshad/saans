"""Shared fixtures. Client tests are offline (respx). DB tests use the docker-compose Postgres.

DB tests run against TEST_DATABASE_URL (default: database `saans_test` on localhost) and
are skipped if Postgres is not reachable.
"""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from saans_core.clients.base import RetryPolicy
from saans_core.clients.openaq import RateLimiter
from saans_core.db.session import make_engine
from saans_core.settings import Settings
from saans_pipelines.common import Sources, open_sources

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"
TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://saans:saans@localhost:5432/saans_test"
)
DATA_TABLES = (
    "weather_hourly",
    "cams_hourly",
    "ground_pm25_hourly",
    "openaq_sensors",
    "fire_counts_daily",
    "ingestion_runs",
)
FAST_RETRY = RetryPolicy(attempts=3, initial_wait_s=0, max_wait_s=0)


def load_json(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text())


def load_text(name: str) -> str:
    return (FIXTURES / name).read_text()


def _ensure_database(url: str) -> None:
    db_url = make_url(url)
    admin = create_engine(db_url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            exists = conn.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": db_url.database}
            )
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{db_url.database}"'))
    finally:
        admin.dispose()


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    try:
        _ensure_database(TEST_DB_URL)
    except OperationalError:
        pytest.skip("Postgres not reachable; run `docker compose up -d`")
    cfg = Config(str(ROOT / "packages/core/alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.set_main_option("sqlalchemy.url", TEST_DB_URL)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    eng = make_engine(TEST_DB_URL)
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine) -> Engine:
    """Engine with all data tables emptied (cities stay seeded)."""
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(DATA_TABLES)} RESTART IDENTITY"))
    return engine


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url=TEST_DB_URL,
        openaq_api_key=SecretStr("test-openaq-key"),
        firms_map_key=None,
    )


@pytest.fixture
async def sources(settings: Settings) -> AsyncIterator[Sources]:
    async with open_sources(
        settings, retry=FAST_RETRY, openaq_limiter=RateLimiter(min_interval_s=0)
    ) as srcs:
        yield srcs
