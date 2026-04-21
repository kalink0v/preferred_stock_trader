# Deployment

> Last updated: April 2026 (**Post-deploy:** run **`alembic upgrade head`** so **`sec_filing_classifications.accession_number`** and its partial unique index exist, and optional columns **`listing_status`**, **`key_dates`**, **`tender_details`** (revision **`b5c8d1e2f3a4`**) for SEC structured facts; then once **`python -m scripts.dedupe_sec_filings`** from **`backend/`** (try **`--dry-run`** first) to merge legacy duplicate SEC rows. Optional **`POST /api/admin/sync-cik-mappings`** (or Admin → Classification → **Sync CIK Mappings**) to populate `securities.cik` so the EDGAR RSS poller can match issuers; see `JOBS_AND_SERVICES.md`. **`sorter_results`:** created by Alembic with Stocksorters — backend entrypoint runs `alembic upgrade head`. **Stocksorters Phase 2** relies on **`price_history`** **OHLCV** (written by **`fetch_prices`** / admin **`POST /api/admin/prices/fetch`**) plus migrations for **`price_history.bid` / `ask`** and **`calculated_metrics.avg_bid_ask_spread_5d` / `change_pct_stddev_20d`** — run `alembic upgrade head` before relying on behavioral sorters. After a cold restore, run at least one price fetch so prior-session highs/lows exist for buying/selling gates (and enough **`price_history`** closes for **z-score** on active buying/selling). `refresh_tokens` migration; auth refresh behavior aligned with docs)

How to run the application locally for development and how to deploy it to production on a single VPS with Docker Compose, Nginx, and Let's Encrypt.

---

## Local Development

### Prerequisites

- Docker & Docker Compose
- Python 3.12+
- Node.js 20+
- Stripe CLI (optional, for billing testing)

### 1. Start Infrastructure

```bash
docker compose up -d
```

This starts PostgreSQL 16 (port 5433) and Redis 7 (port 6379).

### 2. Backend

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate      # Windows
# source .venv/bin/activate  # macOS/Linux

pip install -r requirements.txt
cp .env.example .env         # fill in required values
alembic upgrade head
uvicorn main:app --reload --port 8000
```

`requirements.txt` includes **`email-validator`** (needed for Pydantic **`EmailStr`** on the public **`POST /api/contact`** handler) and **`tweepy`** for optional X/Twitter posting. If Uvicorn exits on import with `email-validator is not installed`, reinstall dependencies (`pip install -r requirements.txt`). With **`RESEND_API_KEY`** set, contact submissions are delivered like other transactional mail; without it, **`EmailService`** logs only (see `docs/ENV_REFERENCE.md`). With all four **`TWITTER_*`** variables set (see **`ENV_REFERENCE.md`**), **`post_twitter_alerts`** registers on startup and writes **`twitter_post_log`**, and **`generate_pre_market_report`** may also post a short **morning report** tweet via **`post_morning_report_tweet`** (link uses **`APP_URL`**); run **`alembic upgrade head`** so that table exists. Set **DISCORD_WEBHOOK_REPORTS** for the daily pre-market embed from **generate_pre_market_report**. Set **DISCORD_WEBHOOK_ALERTS** to register **post_discord_alerts** (default every **5 min**) and to enable **schedule_discord_dispatch** from classifiers; **lembic upgrade head** creates **discord_post_log**. Optional **DISCORD_ALERT_MAX_LOOKBACK_HOURS** / **DISCORD_ALERT_CRON_MINUTE** — see **ENV_REFERENCE.md**. **docker-compose.prod.yml** forwards **DISCORD_*** into the backend container.

### 3. Frontend

```bash
cd frontend
npm install
cp .env.local.example .env.local   # fill in required values
npm run dev
```

Dev command notes:

- `npm run dev` uses webpack for local stability.
- `npm run dev:turbo` is available for Turbopack testing.
- `npm run dev:mem` keeps Turbopack but increases Node memory for troubleshooting.
- `npm run dev:webpack` is an alias for the same webpack dev server as `npm run dev` (useful if scripts change over time).

**Sentry / Next config:** In development, [`frontend/next.config.mjs`](frontend/next.config.mjs) exports the base Next config without `withSentryConfig` to reduce dev-server overhead. Production builds (`npm run build`) still wrap the config with Sentry as before.

The app is now at **http://localhost:3000** (frontend) and **http://localhost:8000** (backend).

### 4. Stripe Webhooks (optional)

```bash
stripe listen --forward-to localhost:8000/api/billing/webhook
```

Copy the webhook signing secret into `STRIPE_WEBHOOK_SECRET` in `backend/.env`.

---

## Production Architecture

Single VPS running Docker Compose with all services:

```
┌─────────────────────────────────────────────────────┐
│  VPS (US East/West)                                 │
│                                                     │
│  ┌──────────┐     ┌───────────┐     ┌───────────┐  │
│  │  Nginx   │────▶│  Frontend │     │  Backend  │  │
│  │ :80/:443 │     │  :3000    │     │  :8000    │  │
│  └──────────┘     └───────────┘     └───────────┘  │
│       │                                   │         │
│       │           ┌───────────┐     ┌─────┴─────┐  │
│       └──────────▶│ Certbot   │     │ PostgreSQL│  │
│                   └───────────┘     │   :5432   │  │
│                                     └───────────┘  │
│                   ┌───────────┐     ┌───────────┐  │
│                   │  Backup   │     │   Redis   │  │
│                   │ (cron)    │     │   :6379   │  │
│                   └───────────┘     └───────────┘  │
└─────────────────────────────────────────────────────┘
```

### Nginx Routing

| Path | Upstream |
|------|----------|
| `/api/*` | `backend:8000` |
| `/health` | `backend:8000/health` |
| `/*` | `frontend:3000` |

### Container Details

| Service | Image | Notes |
|---------|-------|-------|
| `postgres` | `postgres:16` | Persistent volume, healthcheck |
| `redis` | `redis:7-alpine` | AOF persistence, healthcheck |
| `backend` | Custom (Python 3.12-slim) | Multi-stage build with Playwright/Chromium (Invesco, First Trust, and iShares PFF fallback). Entrypoint runs Alembic migrations then Uvicorn. |
| `frontend` | Custom (Node 20-bookworm-slim) | Multi-stage build. `NEXT_PUBLIC_API_URL` baked at build time. |
| `nginx` | `nginx:1.27-alpine` | TLS termination, HSTS, gzip, security headers. Uses `envsubst` at startup to inject `DOMAIN_NAME` into `nginx/nginx.conf.template`. Reloads config every 12h for cert renewals. |
| `certbot` | `certbot/certbot:latest` | Auto-renewal every 12 hours |
| `backup` | Custom | Scheduled `pg_dump` to rclone remote storage |

---

## First-Time Production Deployment

### 1. Server Setup

Provision a VPS (US East/West for scraper reliability) and:

```bash
# Install Docker Engine with compose plugin + Git
# Create non-root deploy user with Docker group access
# Open firewall: 22/tcp, 80/tcp, 443/tcp

sudo mkdir -p /opt/preferred-stock-trader
sudo chown -R "$USER":"$USER" /opt/preferred-stock-trader
git clone <repo-url> /opt/preferred-stock-trader
cd /opt/preferred-stock-trader
chmod +x scripts/*.sh
```

### 2. Configure Environment

```bash
cp scripts/deploy.env.example scripts/deploy.env
# Edit scripts/deploy.env with:
#   GIT_BRANCH, COMPOSE_FILE, APP_ENV_FILE, IMAGE_STRATEGY

# Create .env.prod with all production secrets:
#   POSTGRES_PASSWORD, JWT_SECRET, NEXTAUTH_SECRET,
#   FMP_API_KEY, FRED_API_KEY, STRIPE_SECRET_KEY, etc.
#   DOMAIN_NAME, LETSENCRYPT_EMAIL
#   See docs/ENV_REFERENCE.md for full list
```

> **iShares PFF proxy (recommended for VPS):** VPS/datacenter IPs are often blocked by iShares. Add these two lines to `.env.prod` to enable Webshare static residential proxy for the daily PFF holdings fetch:
> ```
> ISHARES_PROXY_URL=http://user:pass@proxy-host:port
> ISHARES_PROXY_MODE=fallback
> ```
> `fallback` is the safest choice: it tries a direct fetch first and only routes through the proxy when the direct attempt returns no holdings. Use `always` if the VPS IP is reliably blocked. See `docs/ENV_REFERENCE.md` for full details.

### 3. Validate Configuration

```bash
./scripts/validate-prod-config.sh
```

Checks that required env vars are set, required files exist, and compose syntax is valid.

### 4. Deploy

```bash
./scripts/deploy.sh
```

This pulls the latest code, builds/pulls images, runs `docker compose up -d`, and prints service status.

### 5. DNS + TLS Bootstrap

Create DNS records:
- `A` record: `your-domain.com` → VPS IPv4
- Optional `AAAA` record for IPv6

Wait for DNS propagation, then:

```bash
./scripts/init-letsencrypt.sh
docker compose --env-file .env.prod --profile tls -f docker-compose.prod.yml up -d
```

Verify:

```bash
curl -I https://your-domain.com/health
curl -I https://your-domain.com/api/test
```

### Optional: SEC CIK backfill (EDGAR RSS)

The **`poll_edgar_rss_2min`** scheduler job filters new EDGAR Atom filings by **`securities.cik`**. If CIK columns are mostly empty after a fresh import, sign in as an **admin**, open **Admin → Classification**, and run **Sync CIK Mappings** once (or call **`POST /api/admin/sync-cik-mappings`** with a bearer token). This downloads SEC [`company_tickers.json`](https://www.sec.gov/files/company_tickers.json) and fills CIKs from `common_stock_symbol`. Details: `docs/JOBS_AND_SERVICES.md` (`sync_cik_mappings_daily`, `poll_edgar_rss_2min`).

### 6. Stripe Webhook (Production)

In the Stripe Dashboard, create a webhook endpoint:

- **URL:** `https://your-domain.com/api/billing/webhook`
- **Events:** `checkout.session.completed`, `customer.subscription.updated`, `customer.subscription.deleted`, `invoice.paid`, `invoice.payment_failed`

Copy the webhook signing secret to `STRIPE_WEBHOOK_SECRET` in `.env.prod` and redeploy.

**Operational note:** The webhook returns **HTTP 200** after successful signature verification even if a sub-handler throws — errors are logged (and should appear in **Sentry**). That stops Stripe from retrying the same broken delivery forever while you fix data or code. Use logs / Sentry to detect handler failures; do not rely on Stripe’s delivery status alone for “business success.”

---

## TLS Bootstrap Flow

The TLS setup uses a two-phase approach:

1. **HTTP-only phase** (`bootstrap` profile): `nginx_bootstrap` serves only port 80 with ACME challenge support. `certbot_init` obtains the initial certificate via webroot validation.

2. **TLS phase** (`tls` profile): `nginx` serves both 80 (redirect to HTTPS) and 443 (TLS). `certbot_renew` auto-renews every 12 hours.

```bash
# Phase 1: Bootstrap (HTTP only)
docker compose --env-file .env.prod --profile bootstrap -f docker-compose.prod.yml up -d
# Wait for certbot_init to complete...

# Phase 2: Switch to TLS
docker compose --env-file .env.prod --profile bootstrap -f docker-compose.prod.yml down
docker compose --env-file .env.prod --profile tls -f docker-compose.prod.yml up -d
```

---

## Database Migrations

Migrations are managed by Alembic and run automatically on backend startup:

```bash
# backend/scripts/start.sh
alembic upgrade head    # runs before Uvicorn starts
exec uvicorn main:app --host 0.0.0.0 --port "${PORT:-8000}"
```

To create a new migration locally:

```bash
cd backend
alembic revision --autogenerate -m "description of change"
alembic upgrade head
```

Do **not** override the backend `entrypoint` or `command` in production compose -- the migration gate in `start.sh` must run.

**Refresh tokens:** Deployments that include long-lived browser sessions should run migrations that add the `refresh_tokens` table before relying on `POST /api/auth/refresh`. The backend entrypoint runs `alembic upgrade head` automatically; if migrations fail, login may still return tokens while refresh fails until the schema is fixed. After deploy, ensure **both** backend and frontend images include the current auth code: the browser renews tokens through **NextAuth** (JWT callback + optional `SessionProvider` refetch interval); tune **`JWT_ACCESS_TOKEN_EXPIRES_SECONDS`** in `.env.prod` if you need longer access-token TTL (see `docs/ENV_REFERENCE.md`).

---

## Deploying Updates

**Backend-only code changes** (Python/FastAPI, billing, jobs): the running container must use a **new image**. A `git pull` alone does not change behavior until you rebuild:

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --build backend
```

Use the same `--env-file` and compose file paths your server uses (project may live under `/opt/pst` or `/opt/preferred-stock-trader`). Frontend-only changes require rebuilding the `frontend` service (or full stack) because `NEXT_PUBLIC_*` is baked at build time.

### From VPS

```bash
cd /opt/preferred-stock-trader
./scripts/validate-prod-config.sh
./scripts/deploy.sh
```

### From Local Machine

```bash
./scripts/deploy-remote.sh user@your-vps-host
```

Optional env overrides: `DEPLOY_REMOTE_PROJECT_DIR` (default `/opt/preferred-stock-trader`), `DEPLOY_REMOTE_PORT` (default `22`).

---

## Rollback

### Roll Back to a Previous Commit

```bash
cd /opt/preferred-stock-trader
git log --oneline -n 10        # find last known-good SHA
git checkout <sha>
./scripts/deploy.sh
```

### Post-Rollback Verification

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod ps
curl -fsS https://your-domain.com/health
```

---

## Backups

Automated PostgreSQL backups are handled by the `backup` container:

- **Schedule:** Configurable via `BACKUP_CRON_SCHEDULE` (default `0 3 * * *` = daily 3:00 AM)
- **Method:** `pg_dump` → gzip → rclone upload to remote storage
- **Retention:** `BACKUP_RETENTION_DAYS` (default 30) / `BACKUP_KEEP_COUNT` (default 30)
- **Remote:** Configured via `BACKUP_REMOTE_PATH` (e.g. `r2:pst-backups`)

### Restore From Backup

```bash
# Download backup
rclone copyto "remote:bucket/pst-backups/pst_db_YYYYMMDD_HHMMSS.sql.gz" /tmp/pst_restore.sql.gz

# Create fresh database
createdb -h <host> -p <port> -U <user> <restore_db_name>

# Restore
gunzip -c /tmp/pst_restore.sql.gz | psql -h <host> -p <port> -U <user> -d <restore_db_name>
```

### Post-Restore Verification

```sql
SELECT COUNT(*) FROM securities;
SELECT COUNT(*) FROM prices;
SELECT COUNT(*) FROM calculated_metrics;
SELECT COUNT(*) FROM news_articles;
SELECT COUNT(*) FROM sorter_results;
SELECT version_num FROM alembic_version;
```

```bash
curl -i http://127.0.0.1:8000/health
```

---

## Routine Operations

### Health Checks

```bash
curl -fsS https://your-domain.com/health
curl -fsS https://your-domain.com/api/test
```

### Service Status and Logs

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod ps
docker compose -f docker-compose.prod.yml --env-file .env.prod logs --tail 200
docker compose -f docker-compose.prod.yml --env-file .env.prod logs -f backend
```

### Targeted Restarts

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod restart backend
docker compose -f docker-compose.prod.yml --env-file .env.prod restart nginx
```

---

## Troubleshooting

| Symptom | Checks | Likely Cause | Action |
|---------|--------|-------------|--------|
| DB down / API 500 | `docker compose ps`, backend logs, postgres logs | Postgres unhealthy, bad DB creds, migration lock | Restart postgres; verify `.env.prod` DB vars; redeploy |
| TLS bootstrap fails | certbot logs, `dig +short` | DNS not propagated, ports blocked, bad domain var | Fix DNS/firewall; verify `DOMAIN_NAME`; rerun `init-letsencrypt.sh` |
| Scraper job failure | backend job logs | Upstream site blocking, HTML changes, region issue | Retry from US region; check Playwright deps; inspect errors |
| PFF holdings empty / 403 from iShares | backend job logs (`fetch_etf_holdings_daily`) | VPS IP blocked by iShares CDN | Set `ISHARES_PROXY_MODE=fallback` and `ISHARES_PROXY_URL` in `.env.prod`; rebuild + restart backend |
| Migration fails | deploy logs (alembic error) | Bad migration, schema drift | Rollback to last good SHA; fix migration; redeploy |
| Frontend 500 | frontend container logs | Build-time env vars stale | Rebuild frontend with correct `NEXT_PUBLIC_API_URL` |
| Checkout succeeds but “could not sync” / confirm 500 | backend logs for `confirm-checkout-session`, Stripe | Stale backend image, or Stripe subscription missing `current_period_end` on trialing subs | `docker compose ... up -d --build backend`; ensure latest billing code (safe period-end + `trial_end` fallback) is deployed |
| Admin / DB shows **Pro** but user still sees **paywall** | `GET /api/auth/me` vs NextAuth session; backend logs | Stale **NextAuth** cookie (tier from login); webhook may have failed earlier | User **sign out and sign in**, or wait for the next **`POST /api/auth/refresh`** (returns `subscription_tier` for JWT sync). Deploy latest billing webhook if Sentry shows `StripeObject` / `.get` errors. |

---

## File Reference

| File | Purpose |
|------|---------|
| `docker-compose.yml` | Local dev: PostgreSQL + Redis |
| `docker-compose.prod.yml` | Production: full stack with profiles |
| `backend/Dockerfile` | Multi-stage Python image with Playwright |
| `frontend/Dockerfile` | Multi-stage Node image |
| `backend/scripts/start.sh` | Entrypoint: migrations + Uvicorn |
| `nginx/nginx.conf.template` | TLS production Nginx config template (envsubst replaces `$DOMAIN_NAME` at startup) |
| `nginx/nginx.http.conf` | HTTP-only ACME bootstrap config |
| `scripts/deploy.sh` | Pull, build, compose up |
| `scripts/deploy-remote.sh` | SSH wrapper for remote deploy |
| `scripts/init-letsencrypt.sh` | Bootstrap TLS certificates |
| `scripts/validate-prod-config.sh` | Pre-deploy validation |
| `scripts/deploy.env.example` | Deploy behavior config template |
| `ops/backup/` | Backup container + restore scripts |
