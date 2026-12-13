# Saans

Real-time PM2.5 / US-AQI forecaster for Lahore and other Punjab cities. It corrects the
CAMS global forecast with ground-sensor (OpenAQ) measurements. Full spec:
`docs/PROJECT_SPEC.md`. Status and next steps: `PROGRESS.md`.

## Rules

- **One phase at a time.** Never start the next phase unprompted.
- **Update `PROGRESS.md` at the end of every phase** (what was built, how to run it, results,
  known gaps, next phase).
- Plan first for anything non-trivial; verify with lint + mypy + tests before calling it done.
- Secrets live only in `.env` (gitignored). Never print, log or commit keys.

## Folder map

```
apps/web/            Next.js frontend (Phase 4, placeholder)
services/api/        FastAPI backend (Phase 3; package skeleton only)
packages/core/       saans_core: settings, db models, repository, API clients, alembic
pipelines/           saans_pipelines: `saans` CLI (backfill, collect-hourly, quality-report)
ml/                  Forecasting models (Phase 2, placeholder)
tests/               pytest; recorded API fixtures in tests/fixtures/
docs/                Project spec
.github/workflows/   collect.yml (hourly), ci.yml (lint/type/test)
```

## Commands (run from repo root)

```bash
uv sync                                   # install (Python 3.12, uv workspace)
docker compose up -d                      # local Postgres 16
uv run saans migrate                      # alembic upgrade head + seed cities
uv run saans backfill --since 2022-08-01 --city lahore   # resumable history load
uv run saans collect-hourly               # last 48 h + next 48 h, all cities
uv run saans quality-report --city lahore
uv run ruff check . && uv run ruff format --check .      # lint
uv run mypy                               # strict type check
uv run pytest                             # tests (DB tests need docker compose)
uv run alembic -c packages/core/alembic.ini revision --autogenerate -m "msg"  # new migration
```

## Code style

- Python 3.12, fully typed; `mypy --strict` must pass. Pydantic models at API boundaries.
- Small single-purpose functions; pure helpers where possible.
- No `print` in library code: use `logging.getLogger(__name__)`. Only the CLI writes to
  stdout (`typer.echo`).
- Store every timestamp in UTC (`timestamptz`); convert to Asia/Karachi only for display.
- Every DB write is an idempotent upsert on the table's primary key; never plain INSERT
  time-series rows.
- HTTP: async httpx through `saans_core.clients.base.get_with_retry` (tenacity backoff).
  Check the official API docs before adding or changing a field; never guess names.
- Tests: respx + recorded fixtures for clients; real Postgres for DB behaviour.

## Data sources

Open-Meteo Air Quality (CAMS, from 2022-08-04), Open-Meteo Archive + Forecast weather,
OpenAQ v3 (60 req/min, 2,000 req/h; key needed), NASA FIRMS (optional key).
