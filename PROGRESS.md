# Saans: Progress

## Update 2026-12-27: chat runs only on the visitor's own key

The assistant no longer uses any server-side LLM key, so visitors can't spend the owner's
credits. On **Ask Saans** a visitor picks Google Gemini, OpenAI or Anthropic and pastes their
own key. It is kept only in their browser (localStorage) and sent with each question in the
`X-LLM-Key` / `X-LLM-Provider` headers; the API builds a model for that one request (all three
via their OpenAI-compatible endpoints, so no new dependencies) and never stores or logs it
(provider errors are logged by status code only). Without a key, `/v1/chat` returns a
`key_required` event and calls no model. Forecasts, charts, map and alerts need no key.
`LLM_PROVIDER` / `LLM_API_KEY` / `LLM_MODEL` env vars are removed from settings and ignored.
Tests: `tests/test_api.py` (no key, bad provider, visitor key used), `use-llm-key.test.ts`.

Last updated: 2026-12-13. Phases 1–4 are built and tested locally. **Deployment has not been
done** (by request): follow `docs/DEPLOY.md`. A Roman Urdu walkthrough of everything is in
`docs/GUIDE_ROMAN_URDU.md`.

## Phase 1: Data platform ✅

**Built:** uv workspace (Python 3.12), Postgres 16 (docker compose), SQLAlchemy 2 (sync) + Alembic,
async httpx clients with tenacity retries for Open-Meteo Air Quality (CAMS global), Open-Meteo
archive + forecast weather, OpenAQ v3 (rate-limited) and NASA FIRMS; `saans` CLI with resumable
`backfill`, `collect-hourly` (last 48 h + next 48 h) and `quality-report`; hourly GitHub Action.

**Run:** see README "Quick start".

**Results (Lahore):**
- CAMS and weather cover **100%** of hours from 2022-08-04 to now (38,219 h).
- Ground PM2.5 covers **85.9%** of all hours. The early period (2022-08 to 2023-04) is thin: the
  longest gap is 744 h in Feb 2023, when only the US Embassy sensor existed. From 2023-Q2 onward,
  quarterly coverage is 89–100%.
- OpenAQ (backfill finished: 514,614 rows): 118 sensors found within 25 km, 85 with data, **66 usable** (≥720 valid hours, ≤1%
  outliers), including the US Diplomatic Post (15,735 h), Clarity and ~50 AirGradient sensors.
- `collect-hourly` run twice: both runs upserted the same 582 CAMS and 582 weather rows, with 0
  duplicate `(city, ts)` keys. Counts grew by exactly 6 because the clock hour rolled over between
  the runs, adding one new forecast hour per city. Idempotency is also covered by
  `tests/test_idempotency.py`. There is real data for all 6 cities (313 sensors found).

**Known gaps:**
- CAMS global data only exists from 2022-08-04 (not 2022-08-01).
- OpenAQ is flaky (HTTP 500 "lock timeout", 408). Failed chunks are retried by re-running
  `backfill`; finished chunks are skipped.
- Only Lahore is backfilled. The other 5 cities get data from `collect-hourly` only.
- `FIRMS_MAP_KEY` is not set, so fire counts are empty (the feature is optional).
- The backfill ended with 58 failed monthly chunks, almost all from the same few sensors
  (e.g. 16242910, 16034774) in 2026. Other sensors cover those hours, so coverage is unaffected.
- 8 OpenAQ sensors (e.g. 16034748, 16242910) return HTTP 500 on every call. They look broken on
  OpenAQ's side; the job logs them and continues. Skipping them permanently is a possible tidy-up.

## Phase 2: ML forecasting ✅

**Built (`ml/`, `saans-ml` CLI):**
- Dataset: city-hour target = mean of clean sensors. Sensors are dropped when they have <168
  valid hours, >1% out-of-range values or long stuck runs. Readings with <50% coverage are dropped,
  as are per-hour outliers (>3× median).
- Features: CAMS forecast, weather, target lags/rolling stats, calendar (cyclic), fires.
- Leakage-safe direct models for h = 1, 3, 6, 12, 24, 36, 48 (tests for every horizon).
- 8 models: linear, ridge, poly2+ridge, SVR, decision tree, random forest, HistGB, LightGBM.
  Each fits on a log1p target.
- Validation: walk-forward CV (4 folds, gap = h) for choosing; a 60-day hold-out for reporting.
- Optuna TPE (50 trials, seed 42) for the top 3 models at h = 24; LightGBM quantile models for P10/P90.
- Registry: joblib bundles in `ml/artifacts/` plus `model_versions` rows; weekly
  champion/challenger `retrain` (last 14 days; promotes only if MAE improves and unhealthy recall holds).
- Reports: `ml/reports/model_comparison.md`, `ml/reports/figures/`, `ml/reports/MODEL_CARD.md`,
  `ml/reports/data_card_lahore.md`.

**Results:**
Hold-out = the last 60 days (mid-Oct to mid-Dec 2026, i.e. smog season). MAE is in µg/m³:

| h | champion | MAE | persistence | raw CAMS | vs persistence | vs CAMS | P10–P90 coverage |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | linear | 11.3 | 14.3 | 68.7 | −21% | −84% | 74% |
| 3 | ridge | 24.2 | 37.5 | 68.7 | −36% | −65% | 72% |
| 6 | ridge | 31.3 | 62.4 | 68.7 | −50% | −54% | 65% |
| 12 | ridge (tuned) | 34.5 | 84.0 | 68.7 | −59% | −50% | 58% |
| **24** | **ridge (tuned)** | **35.3** | 47.7 | 68.7 | **−26%** | **−49%** | 54% |
| 36 | random forest (tuned) | 37.8 | 90.4 | 68.7 | −58% | −45% | 54% |
| 48 | random forest (tuned) | 37.1 | 57.6 | 68.7 | −36% | −46% | 58% |

Retrained on 14 Dec 2026 after the full Lahore backfill (74 sensors kept, up from 16). Every
horizon improved; the first run (24 h MAE 38.6, 48 h 39.9) is kept as version
`202612131053-af5b450` for rollback. The 60-day hold-out moved forward by a day, so the
baselines changed slightly too.

- ✅ At 24 h the champion beats persistence and raw CAMS. Direct models beat a pooled model
  (LightGBM CV MAE 36.5 vs 38.6). Smog-season scores are reported separately in
  `model_comparison.md`.
- ⚠️ The P10–P90 interval under-covers (54–74% against the 80% target; worse than the first run's
  60–78%), most at 12–36 h.
  Next fix: conformal calibration of the quantiles on CV residuals.
- ⚠️ Extreme peaks (>300 µg/m³) are under-predicted (see `figures/pred_vs_actual_lahore_h24.png`).
- The champion version is `202612132119-9f2cf3b` (artifacts ~17 MB, committed in `ml/artifacts/`).
- Fix found while testing: OpenAQ providers report late, so the newest hour often has only 1 sensor.
  `trim_incomplete_tail` / `complete_hours_mask` now ignore such hours for "current" and the forecast anchor.

No GPU was needed: these are tabular models, and the full comparison took about 35 minutes on a laptop CPU.

## Phase 3: API, agent, alerts ✅

**Built (`services/api`, `saans-api` CLI):**
- FastAPI `/v1`: `health`, `cities`, `cities/{slug}/current|forecast|history`, `model/metrics`,
  `guidance`, `chat` (SSE), `alerts/subscribe|confirm|unsubscribe|vapid-public-key|test-push|push/unsubscribe`.
  It also has: CORS, slowapi rate limits, a request log with request ids, a uniform error schema, and a 5-minute TTL cache.
- Agent: Pydantic AI + **gpt-4o-mini** (cheapest), 5 tools. The rules say: reply in the user's
  language and script, and never invent numbers. A grounding check flags reply numbers that are
  not in any tool output. Answers are capped at 400 tokens; each question has UsageLimits
  (6 requests, 12k tokens); in-memory sessions keep 12 messages.
- Fixed health guidance (US EPA based): 6 categories × 5 groups × English and Urdu, with a disclaimer.
- Alerts: SMTP email (aiosmtplib, the Python equivalent of Nodemailer) uses Jinja2 English/Urdu
  templates, double opt-in, signed tokens and List-Unsubscribe headers. Without `SMTP_HOST`, emails go to
  `services/api/outbox/`. Web Push uses VAPID through pywebpush, and gone subscriptions are deleted.
  The hourly job checks the next 24 h against each user's threshold with a 12-hour cooldown,
  sends an optional 7 AM PKT digest, and writes every send to `alert_log`.
- Dockerfile (multi-stage, uv, non-root, healthcheck) and the compose profile `api`.

**Run:** `uv run saans-api serve` → http://127.0.0.1:8000/docs

**Sample chats:**
Real gpt-4o-mini, 2026-12-13. Total LLM spend for all development calls was well under $0.01;
tests never call the LLM.

> **Q (Roman Urdu):** kal Lahore mein jogging kab karun?
> **A:** Kal Lahore mein jogging karne ka behtareen waqt hai: "Mon 14 Dec, 1 PM PKT – Mon 14 Dec,
> 4 PM PKT: PM2.5 67–194 µg/m³ (Unhealthy)". Is waqt hawa ki quality theek nahi hai, is liye jogging
> se pehle khud ko tayyar karna zaroori hai. *(grounded ✓)*

> **Q (English):** Is it safe for my kids to play outside in Lahore this evening?
> **A:** The air quality in Lahore is currently categorized as "Very Unhealthy" with an AQI of 279.
> It's advisable for children and older adults to stay indoors and avoid all physical activity
> outside this evening. If they have any symptoms, please consult a doctor. *(grounded ✓)*

> **Q (Urdu):** لاہور میں آج رات ہوا کیسی ہوگی؟
> **A:** آج رات لاہور میں ہوا کی کیفیت بہت خراب رہے گی۔ — رات 9 بجے: PM2.5 163–272 µg/m³ (AQI 263) ·
> رات 10 بجے: PM2.5 143–213 µg/m³ (AQI 239) · رات 11 بجے: 147–217 · رات 12 بجے: 139–218 ·
> بہت احتیاط کریں اور باہر جانے سے گریز کریں۔ *(grounded ✓)*

Language and script are detected server-side, so the model gets an explicit "answer in X" instruction.
The health-guidance language follows the user, not the model.

## Phase 4: Web app ✅ (deploy pending)

**Built (`apps/web`, Next.js 16, TypeScript strict):**
- Stack: Tailwind v4 + shadcn/ui, next-themes (dark default), TanStack Query (10-minute refresh,
  keeps last data), Recharts, MapLibre (OpenFreeMap style, no key), next-intl (English + Urdu, RTL,
  Noto Nastaliq Urdu), and lucide icons. Typed client generated from FastAPI OpenAPI (`pnpm gen:api`).
- Pages:
  - `/`: city selector (remembered), hero AQI card, 48 h chart with P10–P90 band and AQI zones,
    best time today, and tips
  - `/city/[slug]`: shareable, with a per-city OG image ("Lahore AQI 245 – Very Unhealthy")
  - `/map`, `/chat` (streaming, suggestions), `/accuracy`, `/alerts` (email + push + iPhone note), and `/about` (attributions)
- PWA: manifest, icons, `public/sw.js` (push + notification click).
- Tests: Vitest + Testing Library (AQI mapping, WCAG contrast of category colours, AQI card,
  RTL, best-time window, SSE parser) and a Playwright smoke test (home + Urdu RTL) with a mocked API.
- `docs/DEPLOY.md`: Neon → SMTP → VAPID → Render → Vercel → Actions → uptime.

**Run:** `cd apps/web && pnpm install && pnpm dev` (API on :8000).

## How to verify everything

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
cd apps/web && pnpm lint && pnpm typecheck && pnpm test && pnpm test:e2e && pnpm build
```

## Next steps

1. Rotate the OpenAI and OpenAQ keys that were pasted in chat.
2. Deploy (`docs/DEPLOY.md`), then set `COLLECTION_ENABLED=true` so the hourly and weekly jobs run.
3. Backfill the other 5 cities and train per-city models (Lahore only for now).
4. Add a FIRMS key (fire feature) and get a native speaker to review the Urdu guidance.
5. After 2–3 weeks live, take the real numbers from `/accuracy` for the README and CV.
