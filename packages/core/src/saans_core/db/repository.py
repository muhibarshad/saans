"""Idempotent writes (Postgres INSERT ... ON CONFLICT DO UPDATE) and ingestion-run bookkeeping."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, cast

from sqlalchemy import ColumnElement, Engine, Table, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from saans_core.db.models import (
    Base,
    CamsHourly,
    City,
    FireCountDaily,
    GroundPm25Hourly,
    IngestionRun,
    OpenAQSensor,
    WeatherHourly,
)
from saans_core.db.session import session_scope
from saans_core.time_utils import utc_now

logger = logging.getLogger(__name__)

Row = Mapping[str, Any]
BATCH_SIZE = 2000


def _batches(rows: Sequence[Row], size: int) -> Iterable[Sequence[Row]]:
    for start in range(0, len(rows), size):
        yield rows[start : start + size]


def upsert(
    session: Session,
    model: type[Base],
    rows: Sequence[Row],
    *,
    conflict_cols: Sequence[str],
    update_where: ColumnElement[bool] | None = None,
) -> int:
    """Insert rows, updating non-key columns on conflict. Returns rows submitted."""
    if not rows:
        return 0
    table = cast(Table, model.__table__)
    update_cols = [c.name for c in table.columns if c.name not in conflict_cols]
    for batch in _batches(rows, BATCH_SIZE):
        stmt = insert(table).values(list(batch))
        set_: dict[str, Any] = {n: stmt.excluded[n] for n in update_cols if n != "fetched_at"}
        if "fetched_at" in update_cols:
            set_["fetched_at"] = utc_now()
        stmt = stmt.on_conflict_do_update(
            index_elements=list(conflict_cols), set_=set_, where=update_where
        )
        session.execute(stmt)
    return len(rows)


def _dedupe(rows: Sequence[Row], key_cols: Sequence[str]) -> list[Row]:
    """Postgres rejects one INSERT touching the same key twice; keep the last occurrence."""
    unique: dict[tuple[Any, ...], Row] = {}
    for row in rows:
        unique[tuple(row[c] for c in key_cols)] = row
    return list(unique.values())


def upsert_cams(session: Session, rows: Sequence[Row]) -> int:
    keys = ("city_id", "ts")
    return upsert(session, CamsHourly, _dedupe(rows, keys), conflict_cols=keys)


def upsert_weather(session: Session, rows: Sequence[Row]) -> int:
    """Upsert weather. A 'forecast' row never overwrites an existing 'archive' row."""
    keys = ("city_id", "ts")
    table = cast(Table, WeatherHourly.__table__)
    excluded = insert(table).excluded
    keep_archive = (table.c.source != "archive") | (excluded.source == "archive")
    return upsert(
        session, WeatherHourly, _dedupe(rows, keys), conflict_cols=keys, update_where=keep_archive
    )


def upsert_ground(session: Session, rows: Sequence[Row]) -> int:
    keys = ("city_id", "sensor_id", "ts")
    return upsert(session, GroundPm25Hourly, _dedupe(rows, keys), conflict_cols=keys)


def upsert_sensors(session: Session, rows: Sequence[Row]) -> int:
    keys = ("city_id", "sensor_id")
    return upsert(session, OpenAQSensor, _dedupe(rows, keys), conflict_cols=keys)


def upsert_fires(session: Session, rows: Sequence[Row]) -> int:
    keys = ("city_id", "date")
    return upsert(session, FireCountDaily, _dedupe(rows, keys), conflict_cols=keys)


def get_cities(session: Session, slugs: Sequence[str] | None = None) -> list[City]:
    """Cities ordered by id, optionally filtered by slug. Unknown slugs raise ValueError."""
    stmt = select(City).order_by(City.id)
    if slugs:
        stmt = stmt.where(City.slug.in_(slugs))
    cities = list(session.scalars(stmt))
    missing = set(slugs or []) - {c.slug for c in cities}
    if missing:
        raise ValueError(f"Unknown city slug(s): {', '.join(sorted(missing))}")
    return cities


def get_sensors(session: Session, city_id: int) -> list[OpenAQSensor]:
    stmt = select(OpenAQSensor).where(OpenAQSensor.city_id == city_id)
    return list(session.scalars(stmt.order_by(OpenAQSensor.distance_m)))


# ---------------------------------------------------------------- ingestion runs


def start_run(engine: Engine, job: str, scope: str | None) -> int:
    """Record a 'running' ingestion run in its own transaction and return its id."""
    with session_scope(engine) as session:
        run = IngestionRun(job=job, scope=scope, status="running", rows=0)
        session.add(run)
        session.flush()
        return run.id


def finish_run(
    session: Session, run_id: int, *, rows: int, status: str, error: str | None = None
) -> None:
    """Mark a run finished. Call inside the same transaction as the data it describes."""
    session.execute(
        update(IngestionRun)
        .where(IngestionRun.id == run_id)
        .values(finished_at=utc_now(), rows=rows, status=status, error=error)
    )


def fail_run(engine: Engine, run_id: int, error: str) -> None:
    """Mark a run failed in a fresh transaction (the data transaction was rolled back)."""
    with session_scope(engine) as session:
        finish_run(session, run_id, rows=0, status="failed", error=error[:4000])


def completed_scopes(engine: Engine, job: str) -> set[str]:
    """Scopes of runs that finished with status 'success' (used to resume backfills)."""
    with session_scope(engine) as session:
        stmt = select(IngestionRun.scope).where(
            IngestionRun.job == job,
            IngestionRun.status == "success",
            IngestionRun.scope.is_not(None),
        )
        return {scope for scope in session.scalars(stmt) if scope is not None}
