"""`saans` command-line interface (Typer). Entry point for every pipeline job."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated

import typer
from alembic import command
from alembic.config import Config

import saans_core
from saans_core.db.session import get_engine
from saans_core.logs import configure_logging
from saans_core.settings import get_settings
from saans_core.time_utils import floor_hour, start_of_day_utc, to_display, utc_now
from saans_pipelines.backfill import DATASETS, BackfillOptions, run_backfill
from saans_pipelines.collect import run_collect_hourly
from saans_pipelines.common import JobSummary, load_cities, open_sources
from saans_pipelines.quality import CityQuality, SeriesQuality, build_report

app = typer.Typer(help="Saans data pipelines.", no_args_is_help=True, add_completion=False)

CityOpt = Annotated[
    list[str] | None,
    typer.Option("--city", "-c", help="City slug (repeatable). Default: all cities."),
]


@app.callback()
def _main() -> None:
    configure_logging(get_settings().log_level)


@app.command()
def migrate() -> None:
    """Apply database migrations (alembic upgrade head) and seed cities."""
    ini = Path(saans_core.__file__).resolve().parents[2] / "alembic.ini"
    cfg = Config(str(ini))
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")
    typer.echo("Database is at the latest migration.")


@app.command()
def backfill(
    since: Annotated[datetime, typer.Option(formats=["%Y-%m-%d"], help="First UTC day.")] = (
        datetime(2022, 8, 1)  # noqa: DTZ001  (date only; interpreted as UTC)
    ),
    until: Annotated[
        datetime | None, typer.Option(formats=["%Y-%m-%d"], help="Last UTC day (default today).")
    ] = None,
    city: CityOpt = None,
    only: Annotated[
        list[str] | None, typer.Option(help=f"Datasets to load: {', '.join(sorted(DATASETS))}.")
    ] = None,
    chunk_days: Annotated[int, typer.Option(min=1, max=366)] = 92,
    max_sensors: Annotated[
        int | None, typer.Option(help="Backfill at most N nearest OpenAQ sensors per city.")
    ] = None,
) -> None:
    """Load history in date chunks. Safe to rerun: finished chunks are skipped."""
    datasets = frozenset(only) if only else DATASETS
    if unknown := datasets - DATASETS:
        raise typer.BadParameter(f"unknown dataset(s): {', '.join(sorted(unknown))}")
    opts = BackfillOptions(
        since=since.date(),
        until=until.date() if until else utc_now().date(),
        chunk_days=chunk_days,
        datasets=datasets,
        max_sensors=max_sensors,
    )
    summary = asyncio.run(_backfill(opts, city))
    _report_summary("backfill", summary)


async def _backfill(opts: BackfillOptions, city: list[str] | None) -> JobSummary:
    engine = get_engine()
    cities = load_cities(engine, city)
    async with open_sources(get_settings()) as sources:
        return await run_backfill(engine, sources, cities, opts)


@app.command("collect-hourly")
def collect_hourly(city: CityOpt = None) -> None:
    """Fetch the last 48 h and next 48 h and upsert them (idempotent)."""
    summary = asyncio.run(_collect(city))
    _report_summary("collect-hourly", summary)


async def _collect(city: list[str] | None) -> JobSummary:
    engine = get_engine()
    cities = load_cities(engine, city)
    async with open_sources(get_settings()) as sources:
        return await run_collect_hourly(engine, sources, cities)


@app.command("quality-report")
def quality_report(
    city: CityOpt = None,
    since: Annotated[datetime, typer.Option(formats=["%Y-%m-%d"])] = (
        datetime(2022, 8, 4)  # noqa: DTZ001  (CAMS global coverage starts here)
    ),
    sensors: Annotated[int, typer.Option(help="Sensor rows to list per city.")] = 15,
) -> None:
    """Print coverage %, gaps, outliers and usable OpenAQ sensors per city."""
    engine = get_engine()
    start = start_of_day_utc(since.date())
    end = floor_hour(utc_now())
    for q in build_report(engine, load_cities(engine, city), start, end):
        _print_city(q, sensors)


def _report_summary(job: str, summary: JobSummary) -> None:
    rows = ", ".join(f"{k}={v}" for k, v in sorted(summary.rows.items())) or "none"
    typer.echo(f"{job}: rows upserted: {rows}; chunks skipped (already done): {summary.skipped}")
    if summary.failed:
        typer.echo(
            f"{len(summary.failed)} step(s) failed: {', '.join(summary.failed[:20])}", err=True
        )
    hard = summary.hard_failures
    if hard:
        typer.echo(f"{len(hard)} critical step(s) failed; exiting with code 1", err=True)
        raise typer.Exit(code=1)
    if summary.failed:
        typer.echo("only single OpenAQ sensors failed (will retry next run); exit code 0", err=True)


def _fmt_ts(ts: datetime | None) -> str:
    return to_display(ts) if ts else "-"


def _series_line(s: SeriesQuality) -> str:
    gap = s.longest_gap
    longest = f"{gap.hours}h from {_fmt_ts(gap.start)}" if gap else "none"
    return (
        f"  {s.name:<27} coverage {s.coverage_pct:5.1f}% ({s.present_hours}/{s.expected_hours} h)"
        f" | own-span {s.own_span_coverage_pct:5.1f}% | gaps {s.gap_count}, longest {longest}"
        f" | outliers {s.outliers}\n"
        f"  {'':<27} first {_fmt_ts(s.first_ts)}  last {_fmt_ts(s.last_ts)}"
    )


def _print_city(q: CityQuality, max_sensors: int) -> None:
    typer.echo(
        f"\n=== {q.city.name} ({q.city.slug})  window {_fmt_ts(q.start)} -> {_fmt_ts(q.end)}"
    )
    for series in (q.cams, q.weather, q.ground):
        typer.echo(_series_line(series))
    usable = q.usable_sensors
    typer.echo(
        f"  OpenAQ sensors: {q.sensors_discovered} discovered within 25 km, "
        f"{len(q.sensors)} with data in window, {len(usable)} usable "
        f"(>= 720 valid hours and <= 1% outliers)"
    )
    recent_cut = q.end - timedelta(days=7)
    for s in q.sensors[:max_sensors]:
        flag = "usable" if s.usable else "      "
        live = "live" if s.last_ts and s.last_ts >= recent_cut else "    "
        dist = f"{s.distance_m / 1000:4.1f}km" if s.distance_m is not None else "   ?  "
        typer.echo(
            f"    {flag} {live} {s.sensor_id:>9} {dist} {(s.provider or '?')[:12]:<12}"
            f" {(s.location_name or '?')[:28]:<28} valid {s.valid_hours:>6} h"
            f"  outliers {s.outliers:>3}  {_fmt_ts(s.first_ts)[:10]} .. {_fmt_ts(s.last_ts)[:10]}"
        )
    typer.echo(f"  Fire-count days stored: {q.fire_days}")


if __name__ == "__main__":  # pragma: no cover
    app()
