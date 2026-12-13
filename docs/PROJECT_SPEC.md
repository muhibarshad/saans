# Saans — Claude Code build guide

Dec 13, 2026 · @muhib

## Overview

**Saans** Lahore aur Punjab ke liye ek real-time smog/PM2.5 forecaster hai. Ye agle 48 ghante ka air quality forecast deta hai, Urdu/English mein AI advisory deta hai, aur AQI khatarnak hone par email aur phone/browser notification ke zariye alert bhejta hai. Ye document Claude Code ko 4 phases mein ye poora project banwane ka complete playbook hai.

**Problem:** CAMS jaise global models Lahore ka PM2.5 aksar ghalat batate hain, kyunke unka resolution \~45 km hai aur local sources (traffic, bhatte, fasal jalana) unmein poori tarah nahi aate. Saans in global forecasts ko ground sensors ke real measurements se **correct** karta hai. Isliye ye sirf ek API wrapper nahi, asal ML value add karta hai.

**Users ko kya milega:**

- Aaj aur agle 48 ghante ka PM2.5 aur US AQI, confidence range ke saath (misal: "kal subah 180–240")
- Sada advisory: school, jogging, mask, khirkiyan band
- Urdu/Roman Urdu chat: "kal bachon ko school bhejun?"
- Email alerts aur phone/browser notifications (Web Push) jab forecast "Unhealthy" se upar jaye

**Ye document kaise use karna hai:**

1. Poora document copy karke apne repo mein `docs/PROJECT_SPEC.md` ke naam se save karo. Claude Code har phase mein isi file ko parhega.
2. "Claude Code workflow" section ek dafa parho aur setup karo.
3. Har phase ka prompt **ek ek karke** Claude Code ko do. Pichla phase test aur commit hone se pehle agla phase mat shuru karo.
4. Har phase ke end par uska "Done checklist" khud verify karo.

Prompts English mein hain, kyunke Claude Code English instructions par sab se consistent kaam karta hai. Explanations Roman Urdu mein hain.

## Tech stack

Stack modern aur free-tier friendly hai. Har cheez interview mein justify ho sakti hai.

| Layer | Choice | Kyun |
| --- | --- | --- |
| Frontend | Next.js (App Router) + TypeScript | SSR, SEO, Vercel par free deploy |
| UI | Tailwind CSS v4 + shadcn/ui + next-themes | Saaf modern design, dark/light mode |
| Charts | Recharts | Forecast line + confidence band |
| Map | MapLibre GL (react-map-gl) | Free, API key nahi chahiye |
| Data fetching | TanStack Query | Caching, auto-refresh |
| i18n | next-intl | English + Urdu (RTL) |
| Backend | FastAPI + Pydantic v2 | Python mein ML ke saath seedha, auto docs |
| Database | PostgreSQL (Neon free tier) + SQLAlchemy 2 + Alembic | Time-series ke liye kaafi, migrations safe |
| ML | scikit-learn, LightGBM, Optuna, pandas | Tumhare seekhe hue models + ek strong gradient-boosting model |
| Agent | Pydantic AI (provider-agnostic tool calling) | Claude, OpenAI ya Gemini, env var se switch |
| Scheduler | GitHub Actions cron | Free, server hamesha on rakhna zaroori nahi |
| Alerts | Email (Resend) + Web Push (PWA, pywebpush) | Pakistan mein bina rukawat chalte hain, free, kisi app ki zaroorat nahi |
| Tooling | uv, pnpm, ruff, mypy, pytest, Vitest | Fast, strict quality |
| Deploy | Vercel (web), Render/Railway (API, Docker), Neon (DB) | Sab ka free tier hai |

**Data sources (sab free):**

- [Open-Meteo Air Quality API](https://open-meteo.com/en/docs/air-quality-api): CAMS ka PM2.5/PM10 forecast. Global data August 2022 se available hai; key nahi chahiye, lekin CAMS aur Open-Meteo ka attribution dena zaroori hai.
- Open-Meteo Weather + Historical Weather API: temperature, humidity, wind, pressure, precipitation.
- OpenAQ v3: ground sensors ka **asal measured** PM2.5. Ye hamara target (ground truth) hai. Free API key chahiye.
- NASA FIRMS (optional): satellite se fire hotspots, yani fasal jalane ka signal.

Interview ke liye ek line: "Ye ek bias-corrected forecaster hai: CAMS ke forecast aur weather ko features bana kar ground sensors ka PM2.5 predict karta hai."

## Claude Code workflow

Har phase ek hi loop mein chalta hai: **plan karo, review karo, implement karo, verify karo, commit karo, clear karo.** Claude Code ki apni docs bhi plan mode mein exploration aur execution ko alag rakhne ki salah deti hain, kyunke seedha coding se aksar ghalat problem solve ho jati hai ([source](https://code.claude.com/docs/en/best-practices)).

### One-time setup

1. Python 3.12+, Node 20+, Docker Desktop aur Git install karo. `uv` (`pip install uv`) aur `pnpm` (`npm i -g pnpm`) bhi.
2. Khali folder banao: `mkdir saans && cd saans && git init`.
3. Ye document `docs/PROJECT_SPEC.md` mein save karo.
4. Free accounts/keys pehle se bana lo:
   - OpenAQ API key (explore.openaq.org)
   - NASA FIRMS MAP\_KEY (firms.modaps.eosdis.nasa.gov, optional, fires ke liye)
   - LLM API key (Anthropic, OpenAI ya Google Gemini mein se koi ek)
   - Resend account (email alerts ke liye). Testing mein sirf apni email par bhej sakte ho; sab ko bhejne ke liye apna domain verify karna parega (Phase 4)
   - Neon (Postgres), Vercel, Render ya Railway accounts (deploy ke waqt)
5. Terminal mein `claude` chalao.

### Har phase ka loop

1. `/clear` chalao taake pichli baat-cheet context na bhare.
2. **Shift+Tab** do dafa dabao jab tak "plan mode" na dikhe. Plan mode mein Claude sirf parhta aur plan banata hai, files change nahi karta.
3. Phase ka prompt paste karo.
4. Plan ko dhyaan se parho. Koi cheez ghalat lage to kaho: "Change X to Y. Update the plan, don't implement yet."
5. Plan theek ho to approve karo. Claude implement karega aur tests chalayega.
6. Phase ka "Done checklist" **khud** verify karo: app chala kar dekho, sirf Claude ki baat par bharosa mat karo.
7. Commit karwao: "Commit this phase with a clear message."
8. Claude `PROGRESS.md` update karega. Agla phase isi file se shuru hoga.

### Golden rules

- **Context bhar jaye to:** "Write current progress and next steps to PROGRESS.md" kaho, phir `/clear` karo aur kaho "Read PROGRESS.md and continue". Isay Document & Clear pattern kehte hain ([source](https://www.datacamp.com/tutorial/claude-code-best-practices)).
- **Error aaye to:** poora error paste karo aur kaho "Find the root cause before changing code. Don't patch symptoms."
- **API keys kabhi chat mein paste mat karo.** Sirf `.env` file mein rakho. Ye file git mein nahi jayegi.
- **Ek waqt mein ek phase.** Agar Claude agla phase khud shuru kare to roko.
- **Chhote follow-ups ke liye plan mode zaroori nahi.** Jaise "button ka rang badlo": isay seedha karwa lo.
- **Kuch samajh na aaye to:** "Explain this file in Roman Urdu" kaho. Project tumhara hai, interview mein tumhe hi samjhana hoga.

## Phase 1: Foundation + data pipeline

**Goal:** monorepo structure, database, aur ek data collector jo pichle 2+ saal ka historical data load kare aur har ghante naya data fetch kare. Is phase ke end tak UI nahi hogi, sirf saaf data hoga. Andaazan 1–2 sessions.

**Prompt (plan mode mein paste karo):**

```text
Read docs/PROJECT_SPEC.md fully. We are building "Saans", a real-time PM2.5/AQI forecaster for Lahore and other Punjab cities. This is PHASE 1 of 4 only: foundation + data pipeline. Do not build ML, API endpoints, agent or frontend yet.

First, plan. Show me the folder structure and every file you will create with a one-line purpose, then wait for approval.

Requirements:

1. Monorepo layout:
   - apps/web/            (empty placeholder for now, Phase 4)
   - services/api/        (FastAPI app, Phase 3; create the package skeleton + config only)
   - packages/core/       (shared Python: settings, db models, data clients)
   - ml/                  (Phase 2 placeholder)
   - pipelines/           (data collection jobs)
   - docs/, .github/workflows/, docker-compose.yml, .env.example, README.md
   Use uv workspaces for Python (Python 3.12), ruff + mypy (strict) + pytest configured in pyproject.toml.

2. Create CLAUDE.md at the root: project summary, folder map, exact commands (install, test, lint, run collector, run db), code style rules (typed, small functions, no print in library code, use logging), and the rule "one phase at a time; update PROGRESS.md at the end of every phase". Keep it under 80 lines.

3. Config: pydantic-settings reading .env. Keys: DATABASE_URL, OPENAQ_API_KEY, FIRMS_MAP_KEY (optional), LLM_PROVIDER, LLM_API_KEY, LLM_MODEL, RESEND_API_KEY, ALERT_FROM_EMAIL, VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY. Commit .env.example only; .env must be gitignored.

4. Database: PostgreSQL 16 via docker-compose for local dev (DATABASE_URL works with Neon later). SQLAlchemy 2.0 typed models + Alembic migrations. Tables:
   - cities (id, name, slug, lat, lon, timezone)  seed: Lahore, Faisalabad, Multan, Gujranwala, Rawalpindi, Islamabad
   - weather_hourly (city_id, ts UTC, temperature_2m, relative_humidity_2m, dew_point_2m, surface_pressure, precipitation, wind_speed_10m, wind_direction_10m, boundary_layer_height if available, source)
   - cams_hourly (city_id, ts, pm2_5, pm10, plus forecast issue time if available)
   - ground_pm25_hourly (city_id, location_id, sensor_id, ts, pm2_5, source='openaq')
   - fire_counts_daily (city_id, date, count within 150 km)  optional
   - ingestion_runs (job, started_at, finished_at, rows, status, error)
   Unique constraints on (city_id, ts[, sensor]) so every job is idempotent (upsert, never duplicates).

5. Data clients in packages/core (httpx async, retries with exponential backoff via tenacity, timeouts, typed responses with pydantic):
   - Open-Meteo Air Quality API (pm2_5, pm10; hourly; supports start_date/end_date and past_days)
   - Open-Meteo Historical Weather API (archive) for backfill and Forecast API for recent + next 48h
   - OpenAQ v3: find PM2.5 sensors within 25 km of each city, then fetch hourly measurements. Respect rate limits.
   - NASA FIRMS (skip gracefully if no key)
   Verify each API's current endpoint and params against its official docs before coding; do not guess field names.

6. Pipelines (CLI with typer):
   - backfill --since 2022-08-01: loads all history in date chunks, resumable.
   - collect-hourly: fetches the last 48h + next 48h forecasts and upserts.
   - quality-report: prints per city coverage %, gaps, outliers (pm2_5 < 0 or > 1000), and how many OpenAQ sensors have usable data.
   Store everything in UTC; convert to Asia/Karachi only for display.

7. GitHub Actions workflow .github/workflows/collect.yml: runs collect-hourly every hour against DATABASE_URL secret.

8. Tests: unit tests for clients using recorded fixtures (respx), and an idempotency test (running the job twice yields the same row count).

9. README: what Saans is, setup in under 10 commands, data source attributions (CAMS / Open-Meteo / OpenAQ).

10. Finish by creating PROGRESS.md: what was built, how to run it, quality-report results, known gaps, next phase.

After implementing: run lint, type check and tests, then run backfill for Lahore only and show me the quality-report output. Ask before backfilling all cities.
```

**Done checklist:**

- [x] `docker compose up -d` ke baad database chal raha hai
- [ ] Lahore ka backfill mukammal hai aur quality-report mein coverage 90%+ hai
  - _Status (2026-12-13): CAMS/weather 100%; ground 85.9% overall (2022-08→2023-04 mein sirf US Embassy sensor tha), 2023-Q2 ke baad 89–100%. Backfill khatam ho gaya; 2022–23 ka gap is liye hai ke tab sensors hi nahi thay._
- [x] OpenAQ se Lahore ke kam az kam 1–2 sensors ka data aa raha hai (agar nahi aa raha to Phase 2 se pehle batao) — 66 usable sensors
- [x] `collect-hourly` do dafa chalane par duplicate rows nahi bantay (0 duplicate keys; dono dafa 582 CAMS rows upsert)
- [x] Tests, ruff aur mypy pass hain
- [x] `.env` git mein commit nahi hui

**Agar OpenAQ data kam ho:** Claude se kaho "List all OpenAQ PM2.5 locations within 50 km of Lahore with their date coverage." Sab se lambi history wala sensor target ke liye use hoga.

## Phase 2: ML training + model comparison

**Goal:** aisa model jo agle 1–48 ghante ka ground-level PM2.5 predict kare aur do baselines ko **saabit taur par** beat kare: (1) persistence, yani "kal bhi aaj jaisa hoga", aur (2) CAMS ka raw forecast. Model in dono ko beat na kare to wo logon ke kaam ka nahi. Andaazan 2–3 sessions.

**Accuracy ke 6 usool (prompt mein shamil hain):**

1. **Time-based validation:** walk-forward split. Random split se future data training mein leak hota hai aur accuracy jhooti aati hai.
2. **Baselines pehle:** har model ka score persistence aur raw CAMS ke saath compare hoga.
3. **Feature engineering hi asal kaam hai:** lags, rolling stats, CAMS forecast, weather forecast, wind ko sin/cos mein, raat/din, smog season, fires.
4. **Log target:** PM2.5 ki values skewed hoti hain (20 se 600 tak), isliye `log1p` par train karo aur predict ke baad wapas convert karo.
5. **Uncertainty:** sirf ek number nahi, range bhi do (quantile models). Logon ke liye "180–240" zyada imaandar jawab hai.
6. **Smog season par alag test:** Nov–Jan ka error alag report karo, kyunke wahi asal imtehaan hai.

**Prompt (plan mode mein paste karo):**

```text
Read CLAUDE.md, PROGRESS.md and docs/PROJECT_SPEC.md. This is PHASE 2 of 4: the ML forecasting pipeline in ml/. Do not build API, agent or frontend yet. Plan first and wait for approval; include the feature list and validation design in the plan.

Task: predict hourly ground-level PM2.5 (OpenAQ, the ground truth) for horizons h = 1, 3, 6, 12, 24, 36, 48 hours ahead, per city. Start with Lahore; design for multiple cities.

1. Dataset builder (ml/data.py):
   - Join ground_pm25_hourly (target; average across valid sensors per city-hour, drop sensors with obviously broken data), cams_hourly and weather_hourly on (city, ts).
   - Handle gaps: never interpolate the target; forward-fill features at most 3 hours; drop rows with missing target.
   - Output a single tidy parquet with a data card: rows, date range, missing %.

2. Features (ml/features.py), all computed ONLY from information available at forecast issue time t (no leakage; add a unit test proving it):
   - Target lags at t: 1, 2, 3, 6, 12, 24, 48, 168 hours; rolling mean/std/max over 6h, 24h, 72h.
   - CAMS pm2_5 and pm10 forecast valid at t+h, plus CAMS value at t and CAMS-vs-ground error at t (bias signal).
   - Weather forecast valid at t+h: temperature, humidity, dew point, pressure, precipitation, wind speed, wind direction as sin/cos, boundary layer height if present. Plus wind speed rolling 24h.
   - Time: hour and day-of-year as sin/cos, day of week, is_weekend, smog_season flag (Oct 15 - Feb 15), Pakistan public holiday flag if easy.
   - Fire counts (last 24h / 72h) if FIRMS data exists.
   Use a direct multi-horizon strategy: one model per horizon (or horizon as a feature; compare both, pick the better).

3. Validation (ml/validate.py): walk-forward / expanding-window TimeSeriesSplit with a gap equal to the horizon. Final holdout = the most recent 60 days, never touched during tuning. Also report metrics separately for smog season (Nov-Jan).
   Metrics: MAE, RMSE, R2, MAPE-free sMAPE, and AQI-category accuracy (US EPA PM2.5 breakpoints, 2024 revision) plus recall for 'Unhealthy or worse' because missing a dangerous day is the costliest error.

4. Models (ml/models.py), all as sklearn Pipelines trained on log1p(target):
   - Baselines: persistence (value at t), seasonal persistence (value at t+h-24), raw CAMS.
   - Linear Regression, Ridge, Polynomial(degree 2) + Ridge, SVR (RBF, scaled), Decision Tree, Random Forest, HistGradientBoosting, LightGBM.
   - Tune the top 3 with Optuna (TimeSeriesSplit CV, 50 trials each, seeded).
   - Uncertainty: LightGBM quantile models for P10 and P90 (or conformal intervals); report interval coverage on holdout (target ~80%).

5. Outputs:
   - ml/reports/model_comparison.md: one table per horizon (model x metric), best model in bold, % improvement over persistence and over raw CAMS.
   - Plots in ml/reports/figures: predicted vs actual on the holdout, error by horizon, feature importance (permutation or SHAP), residuals by hour.
   - ml/reports/MODEL_CARD.md: intended use, data, metrics, limitations (sensor coverage, smog-season extremes), not-medical-advice note.

6. Model registry: save the winning pipeline per city+horizon with joblib to ml/artifacts/{city}/{version}/ plus a metadata.json (features, metrics, train range, git sha). Add table model_versions in the DB (city, version, horizon, metrics json, is_champion, created_at) via Alembic.

7. Retraining (ml/retrain.py + .github/workflows/retrain.yml weekly): retrain on all data, evaluate challenger vs current champion on the last 14 days, promote ONLY if MAE improves and 'Unhealthy' recall does not drop. Log the decision.

8. Inference function predict(city, issue_time) -> list of {ts, horizon, pm25, p10, p90, aqi, category}. Write forecasts to a forecasts table (city, issue_time, target_ts, horizon, pm25, p10, p90, model_version). Add predict to the hourly GitHub Action after collection.

Rules: set random seeds, no data leakage, tests for features and for the AQI conversion function (EPA breakpoints), keep notebooks out; code in modules. Update PROGRESS.md at the end with the comparison table summary.

After implementing: run the full comparison for Lahore and show me the model_comparison.md summary. If the best model does not beat both persistence and raw CAMS at the 24h horizon, stop and propose improvements before going further.
```

**Done checklist:**

- [x] `model_comparison.md` mein saare models aur baselines ka table hai
- [x] 24h horizon par best model persistence aur raw CAMS dono se behtar hai (MAE kam) — 38.6 vs 53.6 vs 72.6
- [x] Smog season ka alag score report hua hai
- [ ] P10–P90 range holdout par \~80% waqt sahi nikalti hai
  - _Abhi 60–78% (24h par 74%). Agla qadam: conformal calibration._
- [x] Leakage test pass hai
- [ ] `forecasts` table har ghante bhar raha hai
  - _`saans-ml predict` locally chalta hai; har ghante ke liye deploy + `COLLECTION_ENABLED=true` chahiye._

**Results samajhna:** Claude se kaho "Explain the model comparison results in Roman Urdu: which model won, why, and where it fails." Interview mein yahi baat sab se zyada impress karti hai: tumhe pata ho ke model kahan fail hota hai.

## Phase 3: Backend API + Urdu AI agent

**Goal:** FastAPI backend jo forecasts serve kare, aur ek AI agent jo Urdu/Roman Urdu/English mein sawalon ka jawab **sirf asli data aur tools** se de. Agent khud numbers nahi banayega, aur health advice fixed rules se aayegi, LLM ki apni marzi se nahi. Andaazan 1–2 sessions.

**Prompt (plan mode mein paste karo):**

```text
Read CLAUDE.md, PROGRESS.md and docs/PROJECT_SPEC.md. This is PHASE 3 of 4: the FastAPI backend and the AI agent in services/api. Do not build the frontend yet. Plan first (endpoints, schemas, agent tools, prompts) and wait for approval.

1. FastAPI app (async SQLAlchemy, Pydantic v2 response models, versioned under /v1):
   - GET /v1/health  (db ok, latest data timestamp, champion model version)
   - GET /v1/cities
   - GET /v1/cities/{slug}/current   latest observed PM2.5 + AQI + category + observed_at + source
   - GET /v1/cities/{slug}/forecast?hours=48   hourly pm25, p10, p90, aqi, category from the latest issue
   - GET /v1/cities/{slug}/history?days=7   observed vs what we had forecast (shows honesty/accuracy)
   - GET /v1/model/metrics   champion metrics per horizon from model_versions (for an 'Accuracy' page)
   - POST /v1/chat   streaming (SSE) agent responses
   - POST /v1/alerts/subscribe, GET /v1/alerts/confirm, GET /v1/alerts/unsubscribe (channel: email or webpush, city, threshold, language)
   Add CORS for the web origin, rate limiting (slowapi) especially on /chat, request logging, consistent error schema, and response caching (5 min) for forecast endpoints.

2. Health guidance module (services/api/guidance.py): deterministic, rule-based advice per US AQI category for: general public, children/elderly, people with asthma/heart conditions, outdoor workers, schools. Text in English and Urdu (Nastaliq script) written by you, reviewed by me. Base it on US EPA AQI guidance. Always include a short 'not medical advice' note.

3. Agent (services/api/agent/) using Pydantic AI, provider and model chosen by env vars (LLM_PROVIDER, LLM_MODEL) so I can use Anthropic, OpenAI or Gemini:
   Tools:
   - get_current_aqi(city)
   - get_forecast(city, hours)  returns pm25 with p10-p90 range and categories
   - get_best_time_window(city, activity, within_hours)  finds the cleanest 1-3h window for e.g. jogging
   - get_health_guidance(category, group)
   - list_cities()
   System prompt rules:
   - Reply in the user's language and script: English, Urdu, or Roman Urdu.
   - Never state an AQI/PM2.5 number that did not come from a tool in this conversation; if tools fail, say data is unavailable.
   - Always mention the forecast range and time, e.g. 'kal subah 8 baje: 180-240'.
   - Health advice only from get_health_guidance; no diagnoses; suggest a doctor for symptoms.
   - Keep answers short (3-6 lines), practical, kind.
   - Off-topic questions: politely steer back to air quality.
   Stream tokens via SSE. Store conversations only in memory (no personal data in DB).

4. Alerts (services/api/alerts/), two channels, no Telegram (it is restricted in Pakistan):
   - Email via Resend (Python SDK). Bilingual HTML + plain-text templates (Jinja2), English and Urdu. Double opt-in: subscribing sends a confirm link; nothing is sent until confirmed. Every email has a one-click unsubscribe link (signed token, itsdangerous) and List-Unsubscribe header. Store only email, city, threshold, language, confirmed flag.
   - Web Push via pywebpush with VAPID keys (add a CLI command to generate them). Store push subscriptions; delete a subscription when the push service returns 404/410.
   Alert job (in the hourly GitHub Action): if the forecast for the next 24h crosses a subscriber's threshold and no alert was sent to them in the last 12h, send one alert with the peak time and the p10-p90 range plus one line of guidance. Also an optional daily morning digest at 7 AM Asia/Karachi. Log every send in an alert_log table.

5. Tests: endpoint tests with httpx AsyncClient and a test database; agent tests with a fake model (Pydantic AI TestModel/FunctionModel) to verify tool calls and the 'no invented numbers' rule; guidance tests for every category.

6. Dockerfile for the API (multi-stage, uv, non-root user, healthcheck) and add api to docker-compose.

7. Update PROGRESS.md and README (API docs link /docs, example curl requests, example chats).

After implementing: run the tests, start the API, and show me 3 sample chats: one in English, one in Roman Urdu ('kal Lahore mein jogging kab karun?'), one in Urdu script.
```

**Done checklist:**

- [x] `localhost:8000/docs` par saare endpoints chal rahe hain
- [x] Roman Urdu sawal ka jawab Roman Urdu mein aata hai, sahi numbers aur range ke saath (PROGRESS.md mein samples)
- [ ] API key hata kar test karo: agent ko "data unavailable" kehna chahiye, numbers nahi banane chahiye
- [ ] Apni email se subscribe karo: confirm email aata hai, test alert aata hai, aur unsubscribe link kaam karta hai
- [ ] Health guidance ka Urdu text **khud parh kar** check karo; ghalat ya ajeeb ho to theek karwao

## Phase 4: Frontend + deployment

**Goal:** ek khoobsurat, tez aur mobile-first web app jo aam aadmi bhi 5 second mein samajh le ("aaj bahar jana theek hai ya nahi"), aur poora system live deploy ho. Andaazan 2–3 sessions.

**Design direction:** saaf aur calm design. Bara AQI number, uska category rang (EPA colours), aur ek line ki advice. Dark mode default rakho, kyunke smog ke din aksar dhundle hotay hain. Gradients aur animations kam rakho, readability zyada.

**Prompt (plan mode mein paste karo):**

```text
Read CLAUDE.md, PROGRESS.md and docs/PROJECT_SPEC.md. This is PHASE 4 of 4: the web app in apps/web and production deployment. Plan first (pages, components, design tokens, deploy steps) and wait for approval.

1. Stack: Next.js (latest stable, App Router, TypeScript strict), Tailwind CSS v4, shadcn/ui, next-themes (dark default + light), TanStack Query (auto-refresh every 10 min), Recharts, react-map-gl with MapLibre and a free style (no API key), next-intl with English + Urdu (RTL, Noto Nastaliq Urdu font for Urdu; Inter/Geist for English), lucide-react icons. Generate a typed API client from the FastAPI OpenAPI schema (openapi-typescript).

2. Pages:
   - / (Home): city selector (remember choice in localStorage), hero card with current AQI as a big number in its EPA category colour, category name, 'updated X min ago', one-line advice; a 48h forecast chart with the p10-p90 band shaded and category colour zones in the background; 'Best time to go out today' card; quick tips for kids / elderly / asthma.
   - /map: all cities as colour-coded markers with current AQI and a mini forecast on click.
   - /chat: chat UI with the agent (streaming, suggested questions in Roman Urdu and English, mobile-friendly).
   - /accuracy: 'How accurate are we?' observed vs forecast for the last 7 days, MAE per horizon vs CAMS and persistence (from /v1/model/metrics). This page builds trust; make it clear and honest.
   - /alerts: subscribe form (email, city, AQI threshold, language) and an 'Enable notifications' button for Web Push. Explain that on iPhone the app must first be added to the Home Screen; Android Chrome works directly. Show a 'Send test notification' button.
   - /about: what Saans is, data sources with required attributions (CAMS, Open-Meteo, OpenAQ, NASA FIRMS), model card summary, not-medical-advice disclaimer, GitHub link.

3. Design system: define tokens in Tailwind theme (EPA AQI colours with accessible text contrast in both themes, spacing, radius). Mobile-first; test at 360px width. Skeleton loaders, empty and error states (API down -> friendly message + last known data). Accessibility: semantic HTML, keyboard navigation, aria labels on charts, WCAG AA contrast. Lighthouse >= 90 on performance and accessibility.

4. SEO and sharing: metadata per page, Open Graph image generated per city with the current AQI (next/og), so a WhatsApp share shows 'Lahore AQI 245 - Very Unhealthy'. Add a PWA manifest and a service worker (handles push events and notification clicks) so it can be installed on phones.

5. Tests: Vitest + Testing Library for key components (AQI card, category colour mapping, RTL rendering); one Playwright smoke test of the home page.

6. Deployment (write docs/DEPLOY.md step by step for a beginner, then help me execute it):
   - Database: Neon Postgres; run Alembic migrations against it; run backfill.
   - Email: verify a sending domain in Resend (DNS records: SPF, DKIM) so alerts do not land in spam.
   - API: Render or Railway using the Dockerfile; env vars listed; health check /v1/health.
   - Web: Vercel with NEXT_PUBLIC_API_URL.
   - GitHub Actions: hourly collect + predict + alerts, weekly retrain; secrets listed.
   - Uptime check suggestion (free tier) and how to read logs.
   - CI workflow: lint, type check and tests for Python and web on every push.

7. Final polish: root README with screenshots placeholders, architecture diagram (mermaid), model results table, live links, and a 'How I built this' section. Update PROGRESS.md as complete.

After implementing: run all tests and a production build, then walk me through deployment one step at a time, waiting for me to confirm each step.
```

**Done checklist:**

- [ ] Phone par home page 3 second mein khulta hai aur AQI saaf dikhta hai
- [x] Urdu toggle karne par layout RTL ho jata hai aur font Nastaliq hai (Playwright test + browser check)
- [ ] Dark aur light dono theme mein rang aur text parhne mein aasaan hain
- [ ] `/accuracy` page asli numbers dikhata hai
- [ ] Live URL kisi doost ko bhejo; WhatsApp preview mein AQI aaye
- [ ] Hourly GitHub Action green hai aur data update ho raha hai. Phone par notifications on karne ke baad test push aata hai

## Troubleshooting aur CV

### Aam masail aur unka hal

| Masla | Claude Code ko kya kehna hai |
| --- | --- |
| OpenAQ par Lahore ka data kam hai | "List all OpenAQ PM2.5 locations within 50 km with coverage; pick the best sensors and document the choice." |
| Model CAMS se behtar nahi | "Analyse residuals by hour, season and horizon. Propose 3 feature or model changes, test each, report the results." |
| Accuracy shak ke qabil tor par bohat achi hai | "Audit for data leakage: check every feature uses only information available at issue time." |
| Claude ek hi ghalti baar baar kar raha hai | `/clear`, phir "Read PROGRESS.md. The last approach failed because X. Try a different approach." |
| Deploy par error | Poora log paste karo + "Find the root cause, explain it in Roman Urdu, then fix it." |
| Code samajh nahi aa raha | "Explain ml/features.py in Roman Urdu, line by line for the tricky parts." |

### Project ke baad karne wale kaam

- 2–3 hafte live chalne do, phir `/accuracy` page ke asli numbers CV aur LinkedIn par likho. Tab tak numbers mat likho.
- LinkedIn par short demo video (60 sec) aur ek post: problem, approach, result.
- GitHub README mein screenshots aur live link.

### CV bullet points (template, apne asli numbers bharo)

- Built **Saans**, a real-time PM2.5 forecasting platform for 6 Punjab cities, correcting CAMS global forecasts with ground-sensor data; reduced 24h-ahead MAE by **\[X\]%** vs CAMS and **\[Y\]%** vs persistence.
- Engineered an automated pipeline (Open-Meteo, OpenAQ, NASA FIRMS → PostgreSQL) with hourly ingestion, weekly champion/challenger retraining and quantile prediction intervals.
- Compared 8 regression models (Linear, Polynomial, SVR, Decision Tree, Random Forest, HistGB, LightGBM) with walk-forward validation and Optuna tuning.
- Shipped a bilingual (Urdu/English) tool-calling AI agent with email and Web Push alerts that answers air-quality questions using only verified forecast data.
- Full stack: Next.js, TypeScript, Tailwind, FastAPI, Docker, GitHub Actions; deployed on Vercel, Render and Neon.

## Sources

- [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- [Claude Code best practices: planning and context (DataCamp)](https://www.datacamp.com/tutorial/claude-code-best-practices)
- [Open-Meteo Air Quality API](https://open-meteo.com/en/docs/air-quality-api)
