# Saans (سانس)

Saans is a real-time PM2.5 and US-AQI forecaster for Lahore and other Punjab cities
(Faisalabad, Multan, Gujranwala, Rawalpindi, Islamabad).

Global models such as CAMS run at about 45 km resolution, so they often get Lahore's
smog wrong. Saans takes the CAMS forecast and the weather forecast as inputs and learns to
predict what ground sensors actually measure. The goal is a 48-hour forecast with an
uncertainty range, simple health advice in Urdu and English, and alerts when the air turns
unhealthy.

> **Status:** Phase 1 of 4 (foundation and data pipeline) is done. See [PROGRESS.md](PROGRESS.md).
> The ML model, API and web app come in later phases.

## Quick start

You need Python 3.12, [uv](https://docs.astral.sh/uv/) and Docker.

```bash
git clone <this repo> saans && cd saans
cp .env.example .env              # then add your OPENAQ_API_KEY
uv sync                           # install the Python workspace
docker compose up -d              # start Postgres 16
uv run saans migrate              # create tables and seed the 6 cities
uv run saans backfill --since 2022-08-01 --city lahore
uv run saans collect-hourly       # last 48 h plus next 48 h
uv run saans quality-report --city lahore
uv run pytest                     # optional: run the tests
```

`backfill` can be stopped and restarted at any point. Finished chunks are recorded in
`ingestion_runs` and skipped on the next run. OpenAQ allows 60 requests per minute, so a
full Lahore backfill (about 100 sensors) takes roughly 30–40 minutes.

## What gets collected

| Table | Source | Notes |
| --- | --- | --- |
| `cams_hourly` | Open-Meteo Air Quality (CAMS global) | PM2.5 and PM10, from 2022-08-04 |
| `weather_hourly` | Open-Meteo Historical + Forecast API | Temperature, RH, dew point, pressure, rain, wind, boundary-layer height |
| `ground_pm25_hourly` | OpenAQ v3 | Measured hourly PM2.5 for every sensor within 25 km |
| `openaq_sensors` | OpenAQ v3 | Sensor metadata (provider, distance, first and last seen) |
| `fire_counts_daily` | NASA FIRMS (optional) | VIIRS hotspots within 150 km |
| `ingestion_runs` | — | One row per job chunk: status, row count, error |

All timestamps are stored in UTC and shown in Pakistan time (PKT) only for display.

## Running it on a schedule

`.github/workflows/collect.yml` runs `saans collect-hourly` every hour. Add these
repository secrets: `DATABASE_URL` (for example a Neon connection string), `OPENAQ_API_KEY`
and, optionally, `FIRMS_MAP_KEY`.

## Data sources and attribution

- **CAMS**: air-quality forecasts from the Copernicus Atmosphere Monitoring Service,
  delivered through [Open-Meteo](https://open-meteo.com/en/docs/air-quality-api).
  Contains modified Copernicus Atmosphere Monitoring Service information. Neither the
  European Commission nor ECMWF is responsible for any use of this information.
- **Open-Meteo**: weather and air-quality data by [Open-Meteo.com](https://open-meteo.com/),
  licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **OpenAQ**: ground measurements via [OpenAQ](https://openaq.org/). Each location's data
  stays under its original provider's licence (for example the US Department of State
  AirNow program, AirGradient and Hawanama).
- **NASA FIRMS** (optional): fire data from NASA's Fire Information for Resource
  Management System (FIRMS), part of NASA's Earth Science Data and Information System
  (ESDIS).

Saans gives information only. It is not medical advice.
