# Deploying Saans (step by step)

Nothing here has been run yet: deployment is a manual step. Do the steps in order. Every step ends with
a **Check** so you know it worked before moving on. Free tiers are enough to start.

```
GitHub Actions (hourly) ──► Neon Postgres ◄── Render/Railway (FastAPI, Docker) ◄── Vercel (Next.js)
  collect → predict → alerts        ▲                      │
  weekly retrain                    └──── SMTP (email) ────┘  + Web Push (VAPID)
```

## 0. Before you start

- Rotate the keys that were pasted in chat (OpenAI, OpenAQ). Create new ones and put them only in
  `.env` / the hosting dashboards, never in git.
- Accounts: GitHub (have it), [Neon](https://neon.tech), [Render](https://render.com) (or Railway),
  [Vercel](https://vercel.com), an SMTP provider (see step 2), optional NASA FIRMS map key.

## 1. Database: Neon Postgres

1. Neon → New project → region **AWS Singapore** (closest to Pakistan) → Postgres 16.
2. Copy the connection string. Use the **pooled** one for the API and the direct one for migrations.
   Saans accepts `postgresql://...`; it switches the driver to psycopg automatically.
3. On your laptop:

   ```bash
   export DATABASE_URL='postgresql://USER:PASSWORD@HOST/neondb?sslmode=require'
   uv run saans migrate
   uv run saans backfill --since 2022-08-01 --city lahore     # ~1–2 h (OpenAQ rate limit)
   uv run saans-ml predict --city lahore
   ```

   Faster option: copy your local database instead of backfilling again:
   `docker exec saans-db pg_dump -U saans -Fc saans > saans.dump` then
   `pg_restore --no-owner -d "$DATABASE_URL" saans.dump`.

**Check:** `uv run saans quality-report --city lahore` prints coverage numbers against Neon.

## 2. Email (SMTP)

Saans sends email over plain SMTP (`aiosmtplib`), so any provider works:

| Option | Free tier | Setup |
| --- | --- | --- |
| Gmail + App Password | ~500/day | Google account → Security → 2-Step Verification → App passwords. `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USER=you@gmail.com`, `SMTP_PASSWORD=<app password>` |
| Brevo | 300/day | Brevo → SMTP & API → SMTP key. `SMTP_HOST=smtp-relay.brevo.com`, port 587 |
| Your own domain | — | Add the provider's **SPF** and **DKIM** DNS records so mail doesn't land in spam |

Set `ALERT_FROM_EMAIL="Saans <alerts@yourdomain>"` (for Gmail it must be your Gmail address).
If `SMTP_HOST` is empty, emails are written to `services/api/outbox/` instead (handy for testing).

**Check:** run the API locally with the SMTP vars, subscribe on `/alerts`, and the confirmation email arrives.

## 3. Web Push keys

```bash
uv run saans-api gen-vapid
```

Copy `VAPID_PUBLIC_KEY` and `VAPID_PRIVATE_KEY`; set `VAPID_SUBJECT=mailto:you@example.com`.
Generate them once: if you change them, every existing browser subscription stops working.

## 4. API: Render (Docker)

1. Render → New → **Web Service** → connect the GitHub repo.
2. Runtime: **Docker**. Dockerfile path: `services/api/Dockerfile`. Docker context: repo root (`.`).
3. Health check path: `/v1/health`. Instance: Free (sleeps after 15 min idle) or Starter.
4. Environment variables:

   | Name | Value |
   | --- | --- |
   | `DATABASE_URL` | Neon **pooled** URL |
   | `LLM_PROVIDER` | `openai` |
   | `LLM_MODEL` | `gpt-4o-mini` |
   | `LLM_API_KEY` | your new OpenAI key (set a monthly budget limit in the OpenAI dashboard!) |
   | `APP_SECRET_KEY` | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
   | `PUBLIC_API_URL` | `https://<your-service>.onrender.com` |
   | `WEB_ORIGIN` | `https://<your-app>.vercel.app` (CORS) |
   | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `ALERT_FROM_EMAIL` | from step 2 |
   | `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | from step 3 |

5. The image copies `ml/artifacts/`, so the champion models must be in the repo (see step 6) or
   mounted from a disk.

**Check:** `https://<service>.onrender.com/v1/health` → `"db_ok": true`; `/docs` shows the API.

Railway works the same way: New project → Deploy from repo → set `RAILWAY_DOCKERFILE_PATH=services/api/Dockerfile`.

## 5. Web: Vercel

1. Vercel → Add New → Project → import the repo.
2. **Root Directory:** `apps/web` (Framework: Next.js, detected automatically).
3. Environment variables: `NEXT_PUBLIC_API_URL=https://<service>.onrender.com`,
   `NEXT_PUBLIC_SITE_URL=https://<your-app>.vercel.app`.
4. Deploy, then put the Vercel URL into the API's `WEB_ORIGIN` and redeploy the API.

**Check:** open the site on your phone; the AQI shows; share `/city/lahore` on WhatsApp and the
preview shows "Lahore AQI … – …".

## 6. GitHub Actions (hourly pipeline + weekly retrain)

Repo → Settings → Secrets and variables → Actions.

**Secrets:** `DATABASE_URL` (direct Neon URL), `OPENAQ_API_KEY`, `FIRMS_MAP_KEY` (optional),
`APP_SECRET_KEY` (same as the API), `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`,
`ALERT_FROM_EMAIL`, `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`.

**Variables:** `COLLECTION_ENABLED=true` (turns the schedules on), `PUBLIC_API_URL`, `VAPID_SUBJECT`.

- `collect.yml` (hourly, :07): collect → predict → send alerts.
- `retrain.yml` (Sundays 22:30 UTC): champion vs challenger on the last 14 days; commits the new
  models and `ml/reports/retrain_log.md` only if the challenger wins.
- `ci.yml`: lint, types and tests for Python and the web app on every push.

**Check:** Actions → collect-hourly → "Run workflow" → green; `/v1/health` shows a fresh `latest_forecast_issue`.

## 7. Monitoring

- Uptime: [UptimeRobot](https://uptimerobot.com) (free) → HTTP monitor on `/v1/health` every 5 min.
  This also keeps a free Render instance awake during the day.
- Logs: Render → service → Logs (each request is logged with a request id); Vercel → project →
  Logs; GitHub → Actions run logs.
- Costs: OpenAI dashboard → Usage. Chat is limited to 10 requests/min per IP and ~12k tokens per answer.

## Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| `/v1/health` `"status": "degraded"` | No ground data yet: run the hourly workflow |
| Forecast 404 | `saans-ml predict` hasn't run, or `ml/artifacts` is missing in the image |
| CORS error in the browser | `WEB_ORIGIN` doesn't match the Vercel URL exactly (no trailing slash) |
| Emails in spam | Add the SPF/DKIM records; don't send from a free address with a custom domain |
| iPhone push doesn't work | It must be added to the Home Screen first (iOS 16.4+) |
