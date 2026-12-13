"""Shared pipeline plumbing: city refs, client wiring, and the tracked ingestion step."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import httpx
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from saans_core.clients import (
    FirmsClient,
    OpenAQClient,
    OpenMeteoAirClient,
    OpenMeteoWeatherClient,
    RetryPolicy,
    make_http_client,
)
from saans_core.clients.openaq import RateLimiter
from saans_core.db import repository as repo
from saans_core.db.session import session_scope
from saans_core.settings import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CityRef:
    id: int
    slug: str
    name: str
    lat: float
    lon: float


@dataclass
class Sources:
    air: OpenMeteoAirClient
    weather: OpenMeteoWeatherClient
    openaq: OpenAQClient | None
    firms: FirmsClient | None


@dataclass
class JobSummary:
    """Rows written per dataset and the scopes that failed."""

    rows: dict[str, int] = field(default_factory=dict)
    failed: list[str] = field(default_factory=list)
    skipped: int = 0

    def add(self, dataset: str, n: int) -> None:
        self.rows[dataset] = self.rows.get(dataset, 0) + n

    @property
    def ok(self) -> bool:
        return not self.failed

    @property
    def hard_failures(self) -> list[str]:
        """Failures that should fail the run.

        A few OpenAQ sensors answer HTTP 500 on every call. Failed single-sensor steps
        (`openaq:<city>:<sensor>...`) are only warnings as long as other sensors delivered
        rows; CAMS, weather, sensor discovery and fire failures always count.
        """
        sensors_ok = self.rows.get("openaq", 0) > 0
        return [f for f in self.failed if not (sensors_ok and f.startswith("openaq:"))]


def load_cities(engine: Engine, slugs: Sequence[str] | None) -> list[CityRef]:
    with session_scope(engine) as session:
        return [
            CityRef(id=c.id, slug=c.slug, name=c.name, lat=c.lat, lon=c.lon)
            for c in repo.get_cities(session, slugs)
        ]


@asynccontextmanager
async def open_sources(
    settings: Settings,
    *,
    retry: RetryPolicy | None = None,
    openaq_limiter: RateLimiter | None = None,
) -> AsyncIterator[Sources]:
    """Build every client on one shared AsyncClient. Optional sources are None without keys."""
    async with make_http_client(settings.http_timeout_s) as http:
        yield _build_sources(http, settings, retry, openaq_limiter)


def _build_sources(
    http: httpx.AsyncClient,
    settings: Settings,
    retry: RetryPolicy | None,
    limiter: RateLimiter | None,
) -> Sources:
    openaq_key = settings.openaq_api_key.get_secret_value() if settings.openaq_api_key else ""
    firms_key = settings.firms_map_key.get_secret_value() if settings.firms_map_key else ""
    if not openaq_key:
        logger.warning("OPENAQ_API_KEY not set: ground PM2.5 will be skipped")
    if not firms_key:
        logger.info("FIRMS_MAP_KEY not set: fire counts will be skipped")
    return Sources(
        air=OpenMeteoAirClient(http, retry),
        weather=OpenMeteoWeatherClient(http, retry),
        openaq=OpenAQClient(http, openaq_key, retry=retry, limiter=limiter) if openaq_key else None,
        firms=FirmsClient(http, firms_key, retry) if firms_key else None,
    )


async def run_step[T](
    engine: Engine,
    *,
    job: str,
    scope: str,
    fetch: Callable[[], Awaitable[T]],
    write: Callable[[Session, T], int],
    complete: bool = True,
) -> int | None:
    """Fetch, then write in one transaction, recording an ingestion_runs row.

    Status is 'success' when `complete` (the chunk will not change again, so a resumed
    backfill may skip it) and 'partial' otherwise. Returns rows written, or None on failure.
    """
    run_id = repo.start_run(engine, job, scope)
    try:
        data = await fetch()
        with session_scope(engine) as session:
            rows = write(session, data)
            status = "success" if complete else "partial"
            repo.finish_run(session, run_id, rows=rows, status=status)
    except Exception as exc:
        logger.exception("%s %s failed", job, scope)
        repo.fail_run(engine, run_id, f"{type(exc).__name__}: {exc}")
        return None
    logger.info("%s %s: %d rows", job, scope, rows)
    return rows
