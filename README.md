# Saans (سانس): air-quality forecasts for Lahore & Punjab

Saans forecasts **PM2.5 and US AQI 48 hours ahead** for Lahore and five other Punjab cities.
It corrects the CAMS global forecast with what local ground sensors actually measure, then
turns the result into plain advice in **Urdu and English**: on the web, through an AI
assistant, and as email and phone alerts.

Global models like CAMS run at ~45 km resolution and miss Lahore's smog badly (hold-out MAE
69 µg/m³). Saans cuts the 24-hour-ahead error to **35.3 µg/m³: 49% better than CAMS and 26%
better than "same as now"**.

> Status: all four phases are built and tested locally; deployment is next
> ([docs/DEPLOY.md](docs/DEPLOY.md)). Details: [PROGRESS.md](PROGRESS.md).
> Roman Urdu walkthrough: [docs/GUIDE_ROMAN_URDU.md](docs/GUIDE_ROMAN_URDU.md).

| Home | Forecast | Ask Saans (Urdu) |
| --- | --- | --- |
| _screenshot_ | _screenshot_ | _screenshot_ |

## Architecture

```mermaid
flowchart LR
  subgraph Sources
    OM[Open-Meteo<br/>CAMS + weather]
    OAQ[OpenAQ v3<br/>ground sensors]
    FIRMS[NASA FIRMS<br/>fires]
  end
  subgraph Hourly["GitHub Actions (hourly)"]
    C[saans collect-hourly] --> P[saans-ml predict] --> A[saans-api send-alerts]
  end
  R["GitHub Actions (weekly)<br/>champion vs challenger retrain"]
  OM & OAQ & FIRMS --> C
  C & P & A <--> DB[(PostgreSQL)]
  R <--> DB
  DB <--> API[FastAPI /v1<br/>+ Pydantic AI agent]
  API --> LLM[gpt-4o-mini<br/>tool calls only]
  A --> MAIL[SMTP email] & PUSH[Web Push]
  API <--> WEB[Next.js web app<br/>EN/UR · PWA]
```

## Model results (Lahore, 60-day hold-out in smog season)

| Horizon | Champion | MAE µg/m³ | vs persistence | vs raw CAMS | P10–P90 coverage |
| --- | --- | --- | --- | --- | --- |
| 1 h | Linear | 11.3 | −21% | −84% | 74% |
| 6 h | Ridge | 31.3 | −50% | −54% | 65% |
| 24 h | Ridge (Optuna) | **35.3** | **−26%** | **−49%** | 54% |
| 48 h | Random Forest (Optuna) | 37.1 | −36% | −46% | 58% |

The 8 models compared were Linear, Ridge, Polynomial, SVR, Decision Tree, Random Forest,
HistGradientBoosting and LightGBM. The champion was picked on walk-forward CV only, and the
hold-out was never used for selection. Full tables: [ml/reports/model_comparison.md](ml/reports/model_comparison.md),
model card: [ml/reports/MODEL_CARD.md](ml/reports/MODEL_CARD.md).

## Features

- **Forecast:** direct models for horizons 1–48 h with P10–P90 quantile ranges, and a
  leakage test for every horizon.
- **Data pipeline:** resumable backfill, hourly collection, idempotent upserts, retries,
  rate limiting, and a data quality report.
- **AI assistant:** answers in English, Urdu (Nastaliq) or Roman Urdu. Every number comes
  from a tool call, and a grounding check flags anything else. Cost is capped per question.
- **Health guidance:** fixed text based on US EPA advice, covering 6 categories × 5 groups
  in English and Urdu. It is not medical advice.
- **Alerts:** double-opt-in email (SMTP) and Web Push, at most one alert per 12 h, plus an
  optional 7 AM digest.
- **Web app:** dark-first and mobile-first, with RTL Urdu, a city map, an honest
  `/accuracy` page, per-city WhatsApp preview images, and installation as a PWA.

## Quick start

You need Python 3.12 + [uv](https://docs.astral.sh/uv/), Docker, Node 24 + pnpm.

```bash
cp .env.example .env                 # add OPENAQ_API_KEY (chat uses the visitor's own key, added in the website)
uv sync && docker compose up -d && uv run saans migrate
uv run saans backfill --since 2022-08-01 --city lahore   # resumable; ~1–2 h
uv run saans-ml compare --city lahore                    # train + register champions (~35 min CPU)
uv run saans-ml predict --city lahore                    # 48 h forecast
uv run saans-api serve                                   # http://127.0.0.1:8000/docs
cd apps/web && pnpm install && pnpm dev                  # http://localhost:3000
```

No GPU is needed.

| CLI | Commands |
| --- | --- |
| `saans` | `migrate`, `backfill`, `collect-hourly`, `quality-report` |
| `saans-ml` | `build-dataset`, `compare`, `predict`, `retrain` |
| `saans-api` | `serve`, `send-alerts`, `gen-vapid`, `export-openapi` |

## Repository layout

```
packages/core/   settings, SQLAlchemy models, API clients, Alembic migrations
pipelines/       data ingestion CLI
ml/              features, models, validation, registry, reports, artifacts
services/api/    FastAPI, agent, alerts (+ Dockerfile)
apps/web/        Next.js 16 app
tests/           pytest (API fixtures recorded, real Postgres)
docs/            spec, deploy guide, Roman Urdu guide
```

## Quality

```bash
uv run ruff check . && uv run mypy && uv run pytest        # 156 tests
cd apps/web && pnpm lint && pnpm typecheck && pnpm test && pnpm test:e2e
```

CI runs all of the above on every push.

## How I built this

The work went in four phases, each planned first and checked against a "done" checklist:

1. A data platform that can be trusted: idempotent, resumable, and quality-reported.
2. An honest ML comparison against strong baselines, using walk-forward validation, before any UI.
3. An API and agent that cannot invent numbers, with fixed health text.
4. A web app built for a phone on a smoggy morning.

## Data sources & attribution

- **CAMS**: Copernicus Atmosphere Monitoring Service forecasts via
  [Open-Meteo](https://open-meteo.com/en/docs/air-quality-api). Contains modified Copernicus
  information; neither the European Commission nor ECMWF is responsible for any use of it.
- **Open-Meteo**: weather and air-quality APIs, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **OpenAQ**: ground measurements; each location keeps its provider's licence
  (US Department of State AirNow, AirGradient, Clarity, …).
- **NASA FIRMS**: LANCE FIRMS fire data, operated by NASA ESDIS (optional).

Saans gives general information only and is **not medical advice**.
