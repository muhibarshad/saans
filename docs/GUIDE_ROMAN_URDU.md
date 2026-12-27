# Saans: Mukammal Guide (Roman Urdu)

Yeh file batati hai ke **humne kya banaya, kaise chalana hai, aur har concept ka matlab kya hai**.
Aaram se parhein; har section apne aap mein mukammal hai. Asli numbers (model results) `PROGRESS.md`
aur `ml/reports/model_comparison.md` mein hain.

---

## 1. Saans kya hai? (ek paragraph mein)

Saans (سانس) Lahore aur Punjab ke 6 shehron ke liye **PM2.5 aur AQI ki agle 48 ghante ki forecast**
deta hai. Har ghante yeh internet se data uthata hai (CAMS forecast, mausam, zameeni sensors, aag ke
data), ek **machine-learning model** se CAMS ki ghalti theek karta hai, aur nateeja ek website, ek
Urdu/English AI chatbot, email alerts aur phone notifications ke zariye logon tak pohnchata hai.

Iska faida: log jaan sakein ke "aaj bahar jana theek hai ya nahi", bachon/bazurgon/dama ke mareezon
ke liye kya ehtiyaat karni hai, aur school/office apna plan bana sakein.

---

## 2. Poora system ek nazar mein

```
 Open-Meteo (CAMS + mausam) ─┐
 OpenAQ (zameeni sensors) ───┼──► pipelines (har ghanta) ──► PostgreSQL
 NASA FIRMS (aag) ───────────┘                                  │
                                                                ▼
                                    ml/ (features → model → 48h forecast + P10/P90)
                                                                │
                                                                ▼
                        services/api (FastAPI)  ── chatbot (gpt-4o-mini, tools)
                          │        │                └─ email (SMTP) + web push alerts
                          ▼        ▼
                    apps/web (Next.js website, Urdu/English, PWA)
```

| Folder | Kaam |
| --- | --- |
| `packages/core` | Settings, database models, API clients (Open-Meteo, OpenAQ, FIRMS), migrations |
| `pipelines` | `saans` CLI: backfill, collect-hourly, quality-report |
| `ml` | `saans-ml` CLI: dataset, model comparison, predict, retrain |
| `services/api` | `saans-api`: FastAPI, AI agent, alerts |
| `apps/web` | Next.js website |
| `tests` | Python tests (150+); web tests `apps/web/src/**/*.test.tsx` aur `apps/web/e2e` |
| `docs` | Spec, deploy guide, yeh guide |

---

## 3. Kaise chalayein (step by step)

### 3.1 Pehli dafa setup

```bash
cd saans
cp .env.example .env          # phir .env mein apni keys daalein (OPENAQ_API_KEY ...)
uv sync                       # Python packages install
docker compose up -d          # Postgres database start
uv run saans migrate          # database tables banayein
```

### 3.2 Data laana

```bash
uv run saans backfill --since 2022-08-01 --city lahore   # purana data (1-2 ghante, ek dafa)
uv run saans collect-hourly                              # taaza data (har ghante chalta hai)
uv run saans quality-report --city lahore                # data kitna mukammal hai
```

Backfill beech mein ruk jaye to dobara wahi command chalayein: jo hissa ho chuka hai woh skip hota
hai (isay **resumable** kehte hain).

### 3.3 Model train aur forecast

```bash
uv run saans-ml build-dataset --city lahore      # features wala dataset (ml/data/lahore.parquet)
uv run saans-ml compare --city lahore            # 8 models ka muqabla + champion register (~30 min CPU)
uv run saans-ml predict --city lahore            # agle 48 ghante ki forecast database mein
uv run saans-ml retrain --city lahore            # champion vs challenger (hafte mein ek dafa)
```

**GPU ki zaroorat nahi.** Yeh models (LightGBM, Random Forest, Ridge waghera) tabular data par CPU
par hi tez chalte hain. Poora comparison laptop par ~30 minute mein ho gaya. Google Colab ki zaroorat
nahi padi.

### 3.4 API chalana

```bash
uv run saans-api serve            # http://127.0.0.1:8000/docs par saare endpoints
uv run saans-api gen-vapid        # web push ki keys (ek dafa), .env mein daalein
uv run saans-api send-alerts      # alerts bhejna (har ghante workflow chalata hai)
```

### 3.5 Website chalana

```bash
cd apps/web
pnpm install
cp .env.example .env.local        # NEXT_PUBLIC_API_URL=http://localhost:8000
pnpm dev                          # http://localhost:3000
```

### 3.6 Tests aur checks

```bash
uv run ruff check . && uv run mypy && uv run pytest      # Python
cd apps/web && pnpm lint && pnpm typecheck && pnpm test  # Web
pnpm test:e2e                                            # browser wala smoke test
```

### 3.7 Live karna (deploy)

`docs/DEPLOY.md` mein har qadam likha hai: Neon (database) → SMTP (email) → Render (API) →
Vercel (website) → GitHub Actions (har ghante ka kaam). Yeh aap khud karenge.

---

## 4. Concepts: Data aur Database

**PM2.5**: hawa mein 2.5 micrometer se chhote zarre. Itne chhote ke phephron aur khoon tak chale
jaate hain. Unit: µg/m³ (microgram fi cubic meter).

**AQI (Air Quality Index)**: PM2.5 ko 0–500 ke scale par badalna taake aam aadmi samjhe. Hum
**US EPA 2024** ke breakpoints use karte hain: 0–50 Good (hara), 51–100 Moderate (peela), 101–150
Sensitive groups ke liye mazir (narangi), 151–200 Unhealthy (laal), 201–300 Very Unhealthy (jamni),
301+ Hazardous (maroon). Code: `ml/src/saans_ml/aqi.py` aur `apps/web/src/lib/aqi.ts`.

**CAMS**: Europe ka global air-quality forecast model (Copernicus). Poori duniya ke liye forecast
deta hai lekin Lahore mein aksar ghalat hota hai (khaas tor par smog season mein). Hum isay
**Open-Meteo** ke zariye free mein lete hain.

**OpenAQ**: duniya bhar ke zameeni sensors (jaise US Embassy Lahore) ka data. Yeh "asal sach" hai jis
se hum model ko sikhate hain. Rate limit hai (60 requests/minute), is liye `RateLimiter` banaya.

**NASA FIRMS**: satellite se aag (fasal jalana) ki detection. Aag zyada → smog zyada.

**PostgreSQL**: database. **Docker Compose** se laptop par chalta hai.

**SQLAlchemy**: Python se database tables ko classes ki tarah use karna (ORM). Hum ne **sync**
version use kiya (simple aur kaafi tez).

**Alembic migration**: database ke tables mein tabdeeli ka record (`0001`, `0002`, `0003`). Naye
database par `saans migrate` saari tabdeeliyan tarteeb se laga deta hai.

**Upsert / Idempotent**: "agar row hai to update, warna insert" (`INSERT ... ON CONFLICT DO UPDATE`).
Is se ek hi command do dafa chalane par duplicate data nahi banta. Test: `tests/test_idempotency.py`.

**Retry + exponential backoff (tenacity)**: API fail ho (500, 429) to ruk kar dobara koshish; har
dafa zyada intezar (2s, 4s, 8s...) aur thoda random "jitter".

**Backfill vs collect-hourly**: backfill = purana saara data ek dafa; collect-hourly = har ghante
sirf pichle 48 aur agle 48 ghante.

**Data quality report**: kitne ghante ka data hai, kahan gaps hain, kaunse sensor kaam ke hain
(≥720 valid ghante aur ≤1% ajeeb values).

---

## 5. Concepts: Machine Learning

**Supervised regression**: purane examples (input → sahi jawab) se seekh kar number predict karna.
Yahan jawab = agle ghanton ka PM2.5.

**Target (y)**: jo predict karna hai: shehar ke sensors ka ghante wala average PM2.5.
**Features (X)**: jin cheezon se predict karte hain:
- CAMS ki forecast (us waqt ke liye)
- mausam: hawa ki raftaar/simt, temperature, nami (humidity), boundary layer height (hawa kitni
  oonchai tak mix hoti hai; kam ho to smog phansta hai), barish
- pichle ghanton ka PM2.5 (lags), rolling averages
- waqt: ghanta, din, mahina (sin/cos form mein taake 23 aur 0 qareeb samjhe jayein)
- aag ki ginti (FIRMS)

**Data leakage**: ghalti se model ko "mustaqbil" ka data dikha dena. Tab test mein bohat acha lagta
hai lekin asal mein fail. Hum ne har horizon ke liye test likha (`tests/test_ml_features.py`) ke
koi feature issue time ke baad ka data use na kare.

**Horizon (h)**: kitne ghante aage ki forecast: 1, 3, 6, 12, 24, 36, 48.
**Direct multi-horizon**: har horizon ka apna alag model (recursive se zyada mazboot).

**log1p target**: PM2.5 ki values 10 se 800 tak jaati hain; log lene se model bade spikes se pagal
nahi hota. Predict ke baad wapas `expm1` kar dete hain.

**Baselines** (muqable ke liye seedhe tareeqe):
- **Persistence**: "jaisa abhi hai, waisa hi rahega"
- **Raw CAMS**: CAMS ki forecast bilkul waisi hi
Model tabhi faida mand hai jab in dono ko hara de.

**8 models jo compare kiye**: Linear Regression, Ridge (L2 penalty), Polynomial (degree 2) + Ridge,
SVR (RBF kernel), Decision Tree, Random Forest (bohat saare trees ka average), HistGradientBoosting,
LightGBM (trees ek ke baad ek, har naya tree pichli ghalti theek karta hai).

**Validation**:
- **Holdout**: aakhri 60 din bilkul alag rakhe, training mein kabhi nahi dikhaye: final imtihaan.
- **TimeSeriesSplit (walk-forward CV)**: 4 folds, hamesha purane data par train, naye par test,
  beech mein `gap = h` taake leakage na ho. Random shuffle time series mein ghalat hota hai.

**Metrics**:
- **MAE**: average ghalti µg/m³ mein (kam behtar). Hamara main metric.
- **RMSE**: bari ghaltiyon ko zyada saza deta hai.
- **R²**: model variance ka kitna hissa samjha (1 = perfect).
- **sMAPE**: percentage ghalti.
- **AQI category accuracy**: kitni dafa sahi rang/category.
- **Unhealthy recall**: jab hawa waqai mazir thi, kitni dafa humne pakra (alerts ke liye ahem).

**Optuna (TPE)**: hyperparameters (trees kitne, depth, learning rate...) khud dhoondhne wala tool.
Top 3 models ko h=24 par 50 trials diye. `seed=42` taake nateeja dobara wahi aaye (reproducible).

**Quantile regression (P10/P90)**: LightGBM se do extra models jo "10% chance is se kam" aur "90%
chance is se kam" batate hain. Is se **range** milti hai: "PM2.5 180–240". **Interval coverage**
check karta hai ke asal value kitni dafa is range mein aayi (~80% hona chahiye).

**Champion / Challenger**: jo model abhi chal raha hai = champion. Har hafte naya model
(challenger) aakhri 14 din par test hota hai; sirf tab promote hota hai jab MAE behtar ho aur
unhealthy recall kam na ho. Record: `ml/reports/retrain_log.md`.

**Model registry**: har version ki files (`ml/artifacts/lahore/<version>/h24.joblib`) aur database
table `model_versions` mein metrics.

**Model card**: `ml/reports/MODEL_CARD.md`: model kya karta hai, kis data par bana, kahan kamzor hai.

---

## 6. Concepts: API aur AI Agent

**FastAPI**: Python web framework. Endpoints `/v1/...`; documentation khud `/docs` par banti hai.

| Endpoint | Kya deta hai |
| --- | --- |
| `GET /v1/health` | system theek hai? latest data kab ka hai? |
| `GET /v1/cities` | shehron ki list |
| `GET /v1/cities/{city}/current` | abhi ka PM2.5/AQI |
| `GET /v1/cities/{city}/forecast?hours=48` | forecast + range |
| `GET /v1/cities/{city}/history?days=7` | pichla data vs 24h pehle ki forecast |
| `GET /v1/model/metrics` | model ke nateeje |
| `GET /v1/guidance?category=...&language=ur` | sehat ke mashware |
| `POST /v1/chat` | chatbot (streaming) |
| `POST /v1/alerts/subscribe` ... | alerts |

**Pydantic**: data ki shakal (schema) define aur validate karna. Ghalat input → saaf 422 error.

**Rate limiting (slowapi)**: ek IP se zyada requests rokna (chat: 10/minute) taake koi API key ka
paisa na udaye.

**TTL cache**: same sawal 5 minute tak dobara database se nahi poocha jata: tez response.

**CORS**: browser ko batana ke kaunsi website hamari API call kar sakti hai (`WEB_ORIGIN`).

**AI Agent (Pydantic AI + gpt-4o-mini)**: LLM jo khud numbers nahi banata, balki **tools** call
karta hai: `get_current_aqi`, `get_forecast`, `get_best_time_window`, `get_health_guidance`,
`list_cities`. Jawab user ki zabaan aur script mein (English, Urdu, Roman Urdu).

**Grounding check**: jawab mein jo number hai, kya woh kisi tool ke output mein tha? Agar nahi,
website warning dikhati hai ("is number ki tasdeeq nahi hui"). Is se **hallucination** pakri jaati hai.

**SSE (Server-Sent Events)**: jawab lafz-ba-lafz stream hota hai (ChatGPT ki tarah).

**Budget control**: sab se sasta model (gpt-4o-mini), `max_tokens=400`, har sawal par
`UsageLimits` (6 requests, 12k tokens), aur chat history sirf 12 messages. Tests mein **asli LLM
call nahi hoti**: `TestModel` aur `FunctionModel` (nakli model) use hote hain, is liye tests muft hain.

**Health guidance**: sehat ke mashware **fixed** hain (`services/api/src/saans_api/guidance.py`),
US EPA ki guidance par mabni, 6 categories × 5 groups (aam log, bachay/bazurg, dama/dil, bahar kaam
karne wale, schools) × 2 zabaanein. AI inhein badal nahi sakta. Har jagah "yeh tibbi mashwara nahi".

---

## 7. Concepts: Alerts

**Double opt-in**: email subscribe karne par pehle tasdeeqi email jaati hai; link click kiye bina
koi alert nahi jata (spam aur ghalat email se bachao).

**Signed token (itsdangerous)**: confirm/unsubscribe links mein ek dastakhat-shuda code jo koi
badal nahi sakta (`APP_SECRET_KEY` se).

**SMTP (aiosmtplib)**: email bhejne ka standard tareeqa (Nodemailer jaisa, Python mein). Gmail,
Brevo, ya koi bhi provider. `SMTP_HOST` khali ho to email `services/api/outbox/` mein file ban kar
save hoti hai (testing ke liye).

**List-Unsubscribe header**: Gmail waghera mein "Unsubscribe" ka button khud aa jata hai.

**Web Push + VAPID**: browser/phone par notification. VAPID keys server ki pehchaan hain. Expired
subscription (404/410) khud delete ho jaati hai.

**Alert logic**: har ghante: agar agle 24 ghante mein AQI user ki hadd tak pohnche aur pichle 12
ghante mein alert na gaya ho → ek alert (peak waqt, range, ek line mashwara). Subah 7 baje (PKT)
optional daily digest. Sab `alert_log` table mein record.

---

## 8. Concepts: Website

**Next.js (App Router)**: React framework; har folder `src/app/...` ek page hai.
**TypeScript strict**: types ki ghaltiyan build se pehle pakri jaati hain.
**Tailwind CSS + shadcn/ui**: design system (rang, spacing, buttons, cards).
**TanStack Query**: API se data lana, cache karna, har 10 minute auto-refresh; API band ho to
purana data dikhana.
**Recharts**: forecast chart (P10–P90 shaded band, AQI rangon ka background).
**MapLibre (react-map-gl)**: free naqsha (koi API key nahi).
**next-intl**: English/Urdu. Urdu par `dir="rtl"` aur **Noto Nastaliq Urdu** font.
**next-themes**: dark mode (default) aur light mode.
**openapi-typescript**: FastAPI ke schema se TypeScript types khud bante hain
(`uv run saans-api export-openapi` → `pnpm gen:api`).
**PWA + Service Worker**: website phone par app ki tarah install ho sakti hai; `public/sw.js`
notifications dikhata hai.
**Open Graph image**: WhatsApp par `/city/lahore` share karein to preview mein "AQI 245 – Very
Unhealthy" ki tasveer.
**Accessibility**: rang ke saath text bhi, WCAG AA contrast (test se check), keyboard navigation,
charts par `aria-label`.

Pages: `/` (home), `/map`, `/chat`, `/accuracy`, `/alerts`, `/about`, `/city/[slug]`.

---

## 9. Concepts: Engineering practices

- **Monorepo + uv workspace**: saare Python packages ek repo mein, ek lock file (`uv.lock`).
- **Ruff** (lint + format), **mypy --strict** (types), **pytest** (tests), **respx** (nakli HTTP
  responses taake tests internet ke baghair chalein).
- **GitHub Actions**: `ci.yml` (har push par checks), `collect.yml` (har ghanta: collect → predict →
  alerts), `retrain.yml` (har itwaar). Schedules tab chalte hain jab repo variable
  `COLLECTION_ENABLED=true` ho.
- **Docker**: API ki image (`services/api/Dockerfile`), multi-stage, non-root user, healthcheck.
- **Secrets**: keys sirf `.env` mein (git ignore). **Jo keys chat mein paste hui thin unhein
  rotate karein** (OpenAI aur OpenAQ dashboard se nayi banayein).

---

## 10. Isay product kaise banayein (faida kaise uthayein)

1. **Portfolio / CV**: GitHub README + live link + 60 second demo video. CV bullets
   `docs/PROJECT_SPEC.md` ke aakhir mein hain; asli numbers `/accuracy` se 2–3 hafte baad bharein.
2. **Insaniyat ki khidmat**: free public website + WhatsApp share; schools aur clinics ko alerts.
3. **Paisa (B2B ideas)**:
   - Schools/universities: "kal outdoor activity karein ya nahi" daily email: monthly subscription.
   - Construction/delivery companies: workers ke liye shift planning alerts.
   - Hospitals/clinics: dama ke mareezon ko SMS/WhatsApp alerts.
   - API access (`/v1/forecast`) doosri apps ko paid plan par.
   - Sponsored air purifier/mask recommendations (saaf disclosure ke saath).
4. **Agla qadam (scale)**: baaqi 5 shehron ka backfill (`saans backfill --city faisalabad` ...),
   phir har shehar ka model; WhatsApp bot; Karachi/Delhi tak phailana.

---

## 11. Masla aaye to

| Masla | Hal |
| --- | --- |
| Backfill beech mein fail | Wahi command dobara chalayein (resumable) |
| OpenAQ 500/408 errors | Unki server ki masla; retry khud hota hai, baad mein dobara chalayein |
| `/v1/health` "degraded" | Ground data purana; `saans collect-hourly` chalayein |
| Forecast 404 | `saans-ml predict --city lahore` chalayein |
| Chat "key shamil karein" | Chat sirf visitor ki apni API key se chalti hai (website ke Ask Saans page par). Server par koi key nahi |
| Website "API se rabta nahi" | API chal rahi hai? `NEXT_PUBLIC_API_URL` sahi hai? |
| Tests DB error | `docker compose up -d` (Postgres chalu hona chahiye) |
