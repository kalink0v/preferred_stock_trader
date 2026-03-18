# Track 2: Deployment Architecture Execution Plan

**Objective:** deliver a complete, production-ready single-VPS deployment for Beta (50-200 users) using Docker Compose, HTTPS, and operational safeguards, without changing business logic.

**Deployment target:** one DigitalOcean (or similar) VPS in **US East/US West** (to avoid First Trust geo-block issues), Ubuntu 24.04 LTS, Docker Compose orchestration.

**Architecture decision:** run **frontend + backend + postgres + redis + nginx + certbot + backup** via Docker Compose on the VPS. This is simpler for a solo maintainer than split platforms.

**Critical constraints reflected in this plan:**
- APScheduler runs inside FastAPI; production must run **exactly one backend container**.
- Playwright Chromium is required in backend image for Invesco/First Trust scrapers.
- `NEXT_PUBLIC_API_URL` must be set at frontend build time.
- All secrets come from env files or server environment; never hardcoded.

---

## Phase 1: Configuration Hardening

### T2.1.1 - Add centralized runtime settings module
**Files to create/modify:**
- Create: `backend/config.py`

**What to do:**
- Create a Pydantic settings class (`BaseSettings`) that loads env vars and validates at import/startup.
- Required vars (no defaults): `DATABASE_URL`, `JWT_SECRET`, `FMP_API_KEY`, `FRED_API_KEY`, `REDIS_URL`.
- Optional vars (safe defaults): `LLM_API_KEY` (nullable), `LLM_PROVIDER` (default `openai`), `LLM_MODEL` (default model string currently used in codebase).
- Add `ALLOWED_ORIGINS` as either:
  - comma-separated string parsed into list, or
  - JSON list in env; choose one and document clearly.
- Export a singleton settings object (`settings = Settings()`), so startup fails immediately if required values are missing/invalid.

**Verification:**
- Run: `cd backend && python -c "from config import settings; print('ok')"` with all vars set -> prints `ok`.
- Unset one required var (for example `JWT_SECRET`) and rerun -> process exits with clear validation error naming missing var.

**Risks / edge cases:**
- Accidentally keeping defaults for secrets would bypass protection.
- Parsing `ALLOWED_ORIGINS` incorrectly can silently break browser access.

---

### T2.1.2 - Replace env lookups in backend entrypoint and DB layer
**Files to create/modify:**
- Modify: `backend/main.py`
- Modify: `backend/database.py`

**What to do:**
- Replace direct `os.getenv()` env usage with imports from `config.settings`.
- In `main.py`, source CORS origins from `settings.allowed_origins`.
- In `database.py`, source `DATABASE_URL` from `settings.database_url` (remove fallback URL).
- Keep behavior unchanged apart from startup validation and env sourcing.

**Verification:**
- Run backend locally with valid env: `cd backend && uvicorn main:app --port 8000`.
- `curl http://localhost:8000/health` returns 200.
- Browser request from allowed origin succeeds; request from disallowed origin fails CORS preflight.

**Risks / edge cases:**
- Circular imports if `config.py` imports modules that import `database.py`; keep `config.py` dependency-free.

---

### T2.1.3 - Replace env lookups in scheduler and services
**Files to create/modify:**
- Modify: `backend/jobs/scheduler.py`
- Modify any `backend/services/*.py` and `backend/routers/*.py` files still calling `os.getenv()` for required/optional settings.

**What to do:**
- Replace scattered `os.getenv()` usage with `settings`.
- Keep current feature behavior: jobs that are optional based on `LLM_API_KEY` should still skip when key is absent.
- Use one codebase-wide config source (`config.py`) for all env access.

**Verification:**
- Run: `rg "os\.getenv\(" backend` -> only acceptable leftovers are transitional comments/tests (ideally none in app code).
- Start app and confirm scheduler still starts and logs expected job registration.

**Risks / edge cases:**
- Some modules may evaluate settings at import time; ensure optional settings remain optional and do not block startup.

---

### T2.1.4 - Keep local `.env` convenience while preserving strict validation
**Files to create/modify:**
- Modify: `backend/main.py` (if needed)
- Optionally create: `backend/.env.example`

**What to do:**
- Ensure local development can still use `.env` loading (`python-dotenv`) before app initialization.
- Keep strict validation: missing required vars still fail.
- Add/update `.env.example` with all required and optional keys used by `config.py`.

**Verification:**
- With `.env` present and complete: app boots.
- With incomplete `.env`: app fails with explicit message.

**Risks / edge cases:**
- Loading order issues can cause false "missing env var" errors.

---

### T2.1.5 - Create pinned production dependency lock file
**Files to create/modify:**
- Create: `backend/requirements.prod.txt`
- Modify: `backend/requirements.txt` (fix SciPy typo only; keep loose pins)

**What to do:**
- Keep `requirements.txt` as development-oriented loose constraints.
- Fix invalid loose constraint `scipy>=1.17.0` to a real version floor compatible with Python 3.12.
- Generate `requirements.prod.txt` with exact `==` pins including transitive dependencies from a clean env.
- Use a repeatable lock process (recommended: `pip-tools` compile flow) and document generation command in comments or runbook.

**Verification:**
- `cd backend && pip install -r requirements.prod.txt` succeeds on clean environment.
- `pip check` returns no dependency conflicts.

**Risks / edge cases:**
- Platform-specific wheels may differ; generate lock on Linux (matching VPS target) to reduce surprise.

---

## Phase 2: Containerization

### T2.2.1 - Add backend production start script with migration gate
**Files to create/modify:**
- Create: `backend/scripts/start.sh`

**What to do:**
- Shell script should:
  1. run `alembic upgrade head`
  2. if migration succeeds, start Uvicorn (`main:app`)
  3. if migration fails, exit non-zero (container fails loudly).
- Add `set -euo pipefail`.
- Keep Uvicorn single-process defaults (no multi-worker scaleout) due to in-process scheduler.

**Verification:**
- In container: run script with healthy DB -> app starts.
- Point to bad DB URL and run script -> exits non-zero before Uvicorn launch.

**Risks / edge cases:**
- If DB is up but not ready, migration can fail on race; account for this via startup retry/wait in compose dependency checks.

---

### T2.2.2 - Build backend Dockerfile (multi-stage + Playwright Chromium)
**Files to create/modify:**
- Create: `backend/Dockerfile`
- Optional create: `backend/.dockerignore`

**What to do:**
- Multi-stage build:
  - **Stage 1 (builder):** install Python deps from `requirements.prod.txt`, install Playwright Chromium + required system libs.
  - **Stage 2 (runtime):** copy site-packages/binaries and app source, include `backend/scripts/start.sh`.
- Base image: `python:3.12-slim`.
- Install Chromium via Playwright (`playwright install chromium` or `playwright install --with-deps chromium`).
- Create non-root runtime user and run app under that user.
- Add Docker `HEALTHCHECK` against backend `/health` endpoint.

**Verification:**
- `docker build -f backend/Dockerfile -t pst-backend:prod backend` succeeds.
- `docker run --env-file ... pst-backend:prod` passes health check after startup.
- Manual test endpoint: `curl http://<container-host>:8000/health`.

**Risks / edge cases:**
- Missing OS libs causes runtime browser launch failures; validate scraper job after image build.
- Image size will be large (expected, acceptable).

---

### T2.2.3 - Build frontend Dockerfile (containerized Next.js runtime)
**Files to create/modify:**
- Create: `frontend/Dockerfile`
- Optional create: `frontend/.dockerignore`

**What to do:**
- Multi-stage build:
  - **Stage 1:** install npm deps and run `npm run build`.
  - **Stage 2:** production runtime with `npm run start` or `next start`.
- Pass `NEXT_PUBLIC_API_URL` as build arg/env at build time.
- Ensure production mode (`NODE_ENV=production`) and non-root user.

**Verification:**
- `docker build -f frontend/Dockerfile --build-arg NEXT_PUBLIC_API_URL=https://<domain>/api -t pst-frontend:prod frontend` succeeds.
- `docker run -p 3000:3000 pst-frontend:prod` serves app.

**Risks / edge cases:**
- Wrong build-time API URL hardcodes incorrect endpoint in frontend bundle.

---

### T2.2.4 - Add production compose stack
**Files to create/modify:**
- Create: `docker-compose.prod.yml`
- Create: `.env.prod.example` (repo-safe template)

**What to do:**
- Define services: `postgres`, `redis`, `backend`, `frontend`, `nginx`, `certbot`, `backup`.
- Use `restart: unless-stopped` (or `always`) for long-running services.
- Add health checks for postgres/redis/backend/frontend/nginx.
- Persist data with named volumes:
  - postgres data
  - redis data
  - certbot certs/webroot
  - backup workspace
- Wire env from external `.env.prod` on server (never commit real secrets).
- Ensure backend service is single replica and startup depends on DB/Redis health.
- Configure log rotation (`json-file` + `max-size`/`max-file`) to avoid disk exhaustion.

**Verification:**
- `docker compose -f docker-compose.prod.yml config` validates.
- `docker compose -f docker-compose.prod.yml up -d` starts all services healthy.

**Risks / edge cases:**
- `depends_on` does not guarantee full readiness unless health conditions are used.

---

### T2.2.5 - Add compose profiles for bootstrap vs steady-state SSL
**Files to create/modify:**
- Modify: `docker-compose.prod.yml`

**What to do:**
- Add a practical flow for initial certificate provisioning:
  - bootstrap mode with temporary HTTP nginx config and certbot run
  - steady-state mode with TLS nginx config + renewal loop.
- Keep operator experience simple (document exact commands in runbook).

**Verification:**
- Fresh server can obtain first cert and then switch to TLS compose mode without manual file edits.

**Risks / edge cases:**
- Circular dependency if nginx expects cert files before certbot has created them.

---

## Phase 3: Reverse Proxy and SSL

### T2.3.1 - Add Nginx base HTTP config for ACME challenge
**Files to create/modify:**
- Create: `nginx/nginx.http.conf`

**What to do:**
- HTTP server on port 80 serving `/.well-known/acme-challenge/` from shared webroot volume.
- Redirect all other traffic to HTTPS once certificates exist (or keep bootstrap-only config separated).

**Verification:**
- `docker compose ... up nginx` and `curl http://<domain>/.well-known/acme-challenge/test` serves test file.

**Risks / edge cases:**
- Wrong webroot path breaks certbot challenge.

---

### T2.3.2 - Add production TLS reverse proxy config
**Files to create/modify:**
- Create: `nginx/nginx.conf`

**What to do:**
- TLS termination using cert files in `/etc/letsencrypt/live/<domain>/`.
- Proxy routes:
  - `/api/` -> backend container
  - `/health` -> backend `/health`
  - all other paths -> frontend container
- Enable websocket upgrade headers for Next.js/possible future API sockets.
- Enable gzip for text/json/js/css/svg.
- Add security headers (`X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, HSTS).
- Tune proxy/read timeouts suitable for scraper/admin endpoints.

**Verification:**
- `nginx -t` inside container passes.
- `curl -I https://<domain>/health` and `curl -I https://<domain>/api/test` return expected status.
- Frontend page loads over HTTPS and API calls succeed.

**Risks / edge cases:**
- Incorrect `X-Forwarded-*` headers can affect auth callbacks and URL generation.

---

### T2.3.3 - Add certbot issuance and renewal automation
**Files to create/modify:**
- Create: `scripts/init-letsencrypt.sh`
- Modify: `docker-compose.prod.yml` (certbot service + shared volumes)

**What to do:**
- Provide one-time script to:
  1. start nginx in HTTP challenge mode
  2. request cert (`certbot certonly --webroot`)
  3. reload/switch nginx to TLS config.
- Add certbot renewal loop container (for example, twice daily check) with post-renew nginx reload hook.
- Parameterize domain/email via env vars.

**Verification:**
- First issuance succeeds and cert files appear in letsencrypt volume.
- Renewal dry run succeeds (`certbot renew --dry-run`).

**Risks / edge cases:**
- DNS not propagated -> challenge fails.
- Rate limits if repeatedly requesting certs during setup mistakes.

---

### T2.3.4 - Add minimal DNS/region prerequisites to docs
**Files to create/modify:**
- Modify: `docs/BETA/DEPLOY_RUNBOOK.md` (created later in this plan)

**What to do:**
- Document required DNS records (A/AAAA), firewall ports (80/443/22), and VPS region recommendation (US East/West for First Trust scraping reliability).

**Verification:**
- `dig +short <domain>` resolves to VPS IP before certbot run.

**Risks / edge cases:**
- Non-US/EU region may cause First Trust data fetch failures even when app is healthy.

---

## Phase 4: Data Safety (Migrations + Backups)

### T2.4.1 - Enforce migration-on-start in backend container command path
**Files to create/modify:**
- Modify: `backend/Dockerfile`
- Modify: `docker-compose.prod.yml`

**What to do:**
- Ensure backend container entrypoint/command always goes through `backend/scripts/start.sh`.
- Do not allow alternate compose command that bypasses Alembic in production.

**Verification:**
- `docker compose ... up backend` logs show migration step before Uvicorn startup.

**Risks / edge cases:**
- Future operators may override `command`; runbook should explicitly warn against bypassing migration gate.

---

### T2.4.2 - Add backup script (daily pg_dump + compression + upload)
**Files to create/modify:**
- Create: `ops/backup/backup.sh`
- Create: `ops/backup/restore-check.sh` (optional but recommended)

**What to do:**
- Script should:
  - run daily logical backup (`pg_dump -Fc` or compressed SQL)
  - timestamp files
  - upload to S3-compatible object storage (DigitalOcean Spaces recommended) via `rclone` or `aws s3 cp`
  - apply retention (keep last 30 daily backups in remote storage)
  - emit clear exit codes and logs.
- Include preflight checks for required backup env vars.

**Verification:**
- Manual run produces a backup object in bucket path.
- Retention logic deletes old (>30) backups while preserving latest 30.

**Risks / edge cases:**
- Clock/timezone mismatch can break retention pruning logic.
- Upload failures must fail loudly; silent success is unacceptable.

---

### T2.4.3 - Add backup container and scheduler wiring
**Files to create/modify:**
- Create: `ops/backup/Dockerfile` (if custom backup image needed)
- Modify: `docker-compose.prod.yml`

**What to do:**
- Add a dedicated `backup` service that runs cron/supercronic daily.
- Mount backup workspace and inject DB/object-storage credentials via env.
- Keep backup process isolated from app containers.

**Verification:**
- `docker compose ... logs backup` shows scheduled run execution at expected time.

**Risks / edge cases:**
- Container timezone default UTC; document chosen schedule timezone clearly.

---

### T2.4.4 - Document and test restore procedure
**Files to create/modify:**
- Create: `docs/BETA/DEPLOY_RUNBOOK.md` (restore section)
- Optional create: `ops/backup/restore-example.sh`

**Execution note (2026-03-13):**
- Completed in local Docker restore drill:
  - restored backup into fresh DB `pst_restore_drill`
  - verified table counts (`securities`, `prices`, `calculated_metrics`, `news_articles`)
  - verified backend `/health` = `200` against restored DB.

**What to do:**
- Document exact restore workflow into a fresh postgres instance:
  - download backup object
  - create empty DB
  - restore command
  - run integrity checks (`SELECT COUNT(*)` on critical tables).
- Perform one real restore drill in staging/local docker and record outcome.

**Verification:**
- Restore test completes and app can start against restored DB.

**Risks / edge cases:**
- Untested backups are a false safety net; this step is mandatory before Beta go-live.

---

## Phase 5: Deployment Pipeline and Runbook

### T2.5.1 - Add server-side manual deploy script (initial delivery target)
**Files to create/modify:**
- Create: `scripts/deploy.sh`
- Create: `scripts/deploy.env.example` (non-secret template)

**Execution note (2026-03-13):**
- Added `scripts/deploy.sh` with:
  - strict failure mode (`set -euo pipefail`)
  - deploy env loading from `scripts/deploy.env`
  - git fast-forward update, image build/pull strategy, and idempotent `docker compose ... up -d --remove-orphans`
  - post-deploy `docker compose ps`, optional HTTP health check, and recent log tail output.
- Added `scripts/deploy.env.example` as non-secret deploy behavior template.

**What to do:**
- Create idempotent deploy script for VPS:
  1. pull latest git
  2. export/load env file
  3. rebuild or pull images
  4. run `docker compose -f docker-compose.prod.yml up -d --remove-orphans`
  5. print health status and recent logs.
- Fail on first error (`set -euo pipefail`).

**Verification:**
- Running script twice in a row leaves stack healthy (idempotent).

**Risks / edge cases:**
- Script must not echo secrets into logs.

---

### T2.5.2 - Add optional local-to-server wrapper for one-command deploy
**Files to create/modify:**
- Create: `scripts/deploy-remote.sh` (runs SSH command on VPS)

**Execution note (2026-03-13):**
- Added `scripts/deploy-remote.sh` as a simple local wrapper that:
  - connects to VPS via SSH (`[user@]host` arg or env-based target),
  - runs remote `scripts/deploy.sh` from the repo directory,
  - streams remote output and exits non-zero when remote deploy fails.

**What to do:**
- Wrapper script from developer machine:
  - SSH to VPS
  - execute server `scripts/deploy.sh`
  - stream output.
- Keep this simple; no custom orchestrator.

**Verification:**
- Single command from local machine triggers full remote deployment and exits non-zero on failure.

**Risks / edge cases:**
- SSH key or known_hosts issues can block automation.

---

### T2.5.3 - Add lightweight pre-deploy validation script
**Files to create/modify:**
- Create: `scripts/validate-prod-config.sh`

**Execution note (2026-03-13):**
- Added `scripts/validate-prod-config.sh` with minimal explicit checks:
  - required files (`docker-compose.prod.yml`, `.env.prod`, backup script),
  - nginx config presence via glob,
  - required production env vars loaded from env file (names only, values never printed),
  - `docker compose ... config` validation for compose syntax.

**What to do:**
- Validate that required env vars are set (without printing values).
- Validate required files exist (`docker-compose.prod.yml`, nginx configs, backup script, env file).
- Validate compose syntax via `docker compose config`.

**Verification:**
- Script fails when one required var/file is missing; passes when complete.

**Risks / edge cases:**
- Overly strict checks can block legitimate deploy variations; keep checks minimal and explicit.

---

### T2.5.4 - (Optional follow-up) Add GitHub Actions CI and gated deploy
**Files to create/modify:**
- Create: `.github/workflows/ci-deploy.yml`

**What to do:**
- Add workflow on push to `main`:
  - backend tests (`pytest`)
  - frontend lint (`npm run lint`)
  - build backend/frontend images
  - optional SSH deploy step to VPS (manual approval recommended initially).
- Keep this as optional phase after manual deploy is stable.

**Verification:**
- Workflow passes on a normal push and clearly reports failing stage when broken.

**Risks / edge cases:**
- Premature auto-deploy can propagate broken migrations; keep manual control first.

---

### T2.5.5 - Write operator-focused deployment runbook
**Files to create/modify:**
- Create: `docs/BETA/DEPLOY_RUNBOOK.md`

**Execution note (2026-03-13):**
- Expanded `docs/BETA/DEPLOY_RUNBOOK.md` into an operator-focused runbook covering:
  - initial server setup and environment preparation,
  - first-time deploy flow and pre-deploy validation,
  - DNS/TLS bootstrap,
  - deploy updates (server-side and local wrapper),
  - rollback procedure,
  - restore workflow,
  - logs/health/restart commands,
  - troubleshooting matrix (DB down, certbot fail, scraper fail, migration fail).

**What to do:**
- Write practical runbook sections:
  - initial server setup
  - first-time deployment
  - DNS + TLS bootstrap
  - deploy updates
  - rollback to previous git revision/image
  - restore from backup
  - logs, health checks, service restarts
  - troubleshooting matrix (DB down, certbot fail, scraper fail, migration fail).
- Audience: single developer maintainer, not DevOps team.

**Verification:**
- Fresh machine rehearsal: follow runbook top-to-bottom and reach healthy HTTPS app.

**Risks / edge cases:**
- Incomplete runbook creates operational single-point-of-failure in the maintainer's memory.

---

## Sequenced Delivery Checklist (Recommended Execution Order)

1. **Config hardening first** (`T2.1.x`) so all container/runtime paths fail fast on missing secrets.
2. **Dependency lock** (`T2.1.5`) before Dockerfiles to stabilize builds.
3. **Backend/frontend Dockerfiles** (`T2.2.1`-`T2.2.3`) then compose stack (`T2.2.4`-`T2.2.5`).
4. **Nginx + TLS** (`T2.3.x`) and verify public HTTPS traffic.
5. **Migrations + backups + restore drill** (`T2.4.x`) before accepting real users.
6. **Deploy scripts + runbook** (`T2.5.x`) for repeatable operations.

---

## Definition of Done for Track 2

Track 2 is complete when all conditions below are true:
- `docker-compose.prod.yml` can bring up full stack on a clean VPS.
- Backend startup fails immediately when required secrets are missing.
- Backend image includes working Playwright Chromium for Invesco/First Trust jobs.
- HTTPS is active with valid Let's Encrypt cert and auto-renew flow.
- `alembic upgrade head` runs automatically before app process starts.
- Daily backups run automatically, retention is enforced (30 days), and restore drill is documented and proven.
- A single documented deploy command/script can update production safely.
- `docs/BETA/DEPLOY_RUNBOOK.md` exists and is sufficient for first deploy, update, rollback, restart, and restore.

