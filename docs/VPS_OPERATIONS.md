# VPS operations runbook

> Last updated: April 2026 (**Logs:** grep for `poll_edgar_rss`, `edgar_rss`, `sync_cik_mappings`, **`generate_pre_market_report`**, **`post_twitter_alerts`**, **`post_discord_alerts`**, **`run_stocksorters`** (daily + **`run_stocksorters_market_hours`** when FMP is set) when debugging EDGAR RSS, CIK backfill, pre-market reports, X/Discord posting, or Stocksorters; see `JOBS_AND_SERVICES.md`. **SEC accession dedupe:** after a deploy that adds **`accession_number`**, run **`docker compose exec backend python -m scripts.dedupe_sec_filings`** (or equivalent) from **`backend/`** once if you still see duplicate filings for the same issuer; **`--dry-run`** prints counts only. Env file verification; backend rebuild vs `git pull`; auth refresh troubleshooting)

Day-to-day commands for operating **Preferred Stock Trader** on the production VPS (Docker Compose, Git, PostgreSQL, logs). This complements [DEPLOYMENT.md](./DEPLOYMENT.md) (first-time deploy, TLS bootstrap, scripts) and [ENV_REFERENCE.md](./ENV_REFERENCE.md) (environment variables).

**Audience:** you and automation agents with SSH access to the server.

---

## Mental model

| Concept | Production on this VPS |
|--------|-------------------------|
| **App root** | `/opt/pst` — Git repo, `docker-compose.prod.yml`, `.env.prod` |
| **Compose project** | Default project name prefixes containers (e.g. `pst-postgres-1`, `pst-backend-1`) |
| **Stack** | PostgreSQL 16, Redis 7, FastAPI backend, Next.js frontend, Nginx + Certbot (TLS profile) |
| **PostgreSQL role (this VPS)** | **`pst_prod`** — value of `POSTGRES_USER` in `.env.prod`. Use `psql -U pst_prod`; the default image superuser name `postgres` is **not** the app role here. |
| **Config** | Never commit `.env.prod`; paths are relative to **current working directory** |
| **Compose env file** | Production uses **`--env-file .env.prod`** at the repo root (same default as `scripts/deploy.sh` → `APP_ENV_FILE`) |

If `docker compose` reports `couldn't find env file: .../.env.prod`, you are not in `/opt/pst` (or the file is missing there).

### Which env file is actually in use?

**Canonical name for production:** `.env.prod` in `/opt/pst` (matches `docker-compose.prod.yml` comments, `scripts/deploy.sh`, and `scripts/validate-prod-config.sh`).

**Confirm what exists on the server:**

```bash
cd /opt/pst
ls -la .env .env.prod .env.prod.example 2>/dev/null
```

**Confirm what deploy tooling defaults to:**

```bash
grep -n 'APP_ENV_FILE\|ENV_FILE' /opt/pst/scripts/deploy.sh /opt/pst/scripts/validate-prod-config.sh
# Expect: APP_ENV_FILE default .env.prod (deploy.sh); ENV_FILE default .env.prod (validate-prod-config.sh)
```

**Rule for agents:** If `.env.prod` is present, use `docker compose --env-file .env.prod ...` for every prod command. If the server only has `.env` (unusual), pass `--env-file .env` instead — but do **not** guess; list files first.

**Symptom:** `WARN ... The "POSTGRES_PASSWORD" variable is not set` (and similar for `JWT_SECRET`, `NEXTAUTH_*`, etc.). **Cause:** Compose ran **without** loading the prod file (missing `--env-file`, or wrong working directory). **Fix:** `cd /opt/pst` and rerun with `--env-file .env.prod`.

---

## SSH access

- Root login may require a **specific private key**, not the default `id_rsa` / `id_ed25519`.
- Example (Windows PowerShell): `ssh -i C:\Users\<you>\.ssh\<your-key> root@<vps-ip-or-hostname>`
- If `Permission denied (publickey)`, fix key agent / path or add the matching public key on the server — see your host’s SSH setup.

**This project (owner, PowerShell):** connect with the `pstrader` key and production host:

```powershell
ssh -i C:\Users\kalin\.ssh\pstrader root@159.203.99.94
```

**After login:** the shell starts in `/root`. The Git repository is **not** in `$HOME`; use `cd /opt/pst` before `git` or `docker compose`.

---

## Always: work from the app directory

```bash
cd /opt/pst
```

Verify:

```bash
pwd
test -f .env.prod && test -f docker-compose.prod.yml && echo OK
```

---

## Docker Compose invocation

Use the same flags every time so services pick up production env and the correct file:

```bash
cd /opt/pst
docker compose --env-file .env.prod -f docker-compose.prod.yml <subcommand>
```

**Agent shortcut:** set once per shell session to avoid omissions:

```bash
export COMPOSE="docker compose --env-file .env.prod -f docker-compose.prod.yml"
$COMPOSE ps
$COMPOSE logs --tail 100 backend
```

**TLS / Nginx / Certbot:** some flows need the TLS profile (matches [DEPLOYMENT.md](./DEPLOYMENT.md)):

```bash
docker compose --env-file .env.prod --profile tls -f docker-compose.prod.yml up -d
```

---

## Deploy code updates

1. **Pull** the branch you deploy (example: `beta`):

   ```bash
   cd /opt/pst
   git pull origin beta
   ```

2. **Rebuild what changed:**
   - **Backend only** (Python, billing, jobs): `git pull` updates files on disk but **not** the running image until you rebuild. Prefer:

     ```bash
     cd /opt/pst
     docker compose --env-file .env.prod -f docker-compose.prod.yml build --no-cache backend
     docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --force-recreate backend
     ```

     Faster path when you are confident layer cache is fine:

     ```bash
     docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --build --force-recreate backend
     ```

   - **Frontend + backend** (e.g. API URL, billing UI, shared changes): rebuild both; include `--profile tls` if your standard production `up` uses it:

     ```bash
     docker compose --env-file .env.prod --profile tls -f docker-compose.prod.yml up -d --build frontend --force-recreate backend
     ```

**Note:** `git pull` alone does not change running containers until images are rebuilt and services recreated. Alembic runs on backend startup via `backend/scripts/start.sh` ([DEPLOYMENT.md](./DEPLOYMENT.md)).

### Contact form / Resend (smoke test)

After a backend deploy, optional check from any machine (replace host and JSON as needed):

```bash
curl -sS -X POST "https://<your-domain>/api/contact" \
  -H "Content-Type: application/json" \
  -d '{"name":"Smoke Test","email":"you@example.com","subject":"General Inquiry","message":"Deployment verification message."}'
```

Expect **HTTP 200** and JSON `{"status":"success",...}`. Ensure **`.env.prod`** supplies **`RESEND_API_KEY`** and a verified **`EMAIL_FROM_ADDRESS`** domain in Resend; inbound copy goes to **`kalinko@preferredstocktrader.com`** (see `docs/API_REFERENCE.md` § Contact). If the backend container fails to start with **`email-validator is not installed`**, the image was built from an outdated **`requirements.txt`** — rebuild the backend image so **`pip install`** includes **`email-validator`**.

### Verify backend code inside the container matches Git

Paths differ: repo layout uses `backend/`, the container working dir is `/app` (so `jobs/` not `backend/jobs/`).

**On the host (after `git pull`):**

```bash
cd /opt/pst
git rev-parse --short HEAD
grep -n FMPService backend/jobs/fetch_etf_holdings.py || echo "host: OK (no FMPService)"
```

**Inside the running backend container** (proves what image actually serves):

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml exec backend \
  grep -n FMPService /app/jobs/fetch_etf_holdings.py || echo "container: OK (no FMPService)"
```

If the host shows the expected code but the container still shows old lines, the image was not rebuilt — run the **Backend only** build commands above.

---

## PostgreSQL (inside Docker)

### Interactive `psql`

Database name is `POSTGRES_DB` in `.env.prod` (often `pst_db`). On **this** production VPS, **`POSTGRES_USER` is `pst_prod`** — always pass `-U pst_prod` (not `postgres`).

```bash
cd /opt/pst
docker compose --env-file .env.prod -f docker-compose.prod.yml exec postgres psql -U pst_prod -d pst_db
```

If your `POSTGRES_DB` differs, substitute the name from `.env.prod` for `pst_db`.

### One-shot SQL from the host

Use **`pst_prod`** and the database name from `.env.prod`. Do **not** use `-U postgres` here unless you have explicitly created that role.

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml exec -T postgres \
  psql -U pst_prod -d pst_db -c "SELECT 1;"
```

### `psql` gotchas (common mistakes)

1. **Terminate SQL with a semicolon.** Without `;`, `psql` waits for more input (prompt shows `pst_db-#`). Either finish the statement with `;` or type `\r` to cancel the current buffer.
2. **Exit:** `\q` (not `/q`). `\?` for help.
3. **Shell commands belong in the shell**, not inside `psql`. If you paste `docker compose ...` at the `pst_db=#` prompt, you will get a SQL syntax error.
4. **Multi-line paste:** paste one statement at a time, or use a single line ending with `;`.

---

## Logs

**Backend** (structured JSON in production):

```bash
cd /opt/pst
docker compose --env-file .env.prod -f docker-compose.prod.yml logs --tail 100 backend
```

Filter (billing / Stripe):

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml logs --tail 200 backend 2>&1 \
  | grep -iE 'billing|stripe|webhook|subscription|checkout|ERROR'
```

Filter (ETF holdings jobs / scrapers):

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml logs --tail 400 backend 2>&1 \
  | grep -iE 'fetch_etf|etf_holdings|ishares|invesco|first_trust|FMPService|NameError|ERROR|Traceback'
```

Filter (EDGAR RSS poller / CIK sync):

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml logs --tail 400 backend 2>&1 \
  | grep -iE 'poll_edgar|edgar_rss|sync_cik|company_tickers|ERROR|Traceback'
```

Recent window:

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml logs backend --since 30m
```

---

## Inspecting code inside a running container

Example: confirm a line in the backend image:

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml exec backend \
  grep -A2 "subscription_valid_until" models/user.py
```

---

## Database dumps (optional)

**From Windows (PowerShell):** `scp` must be run where the **local** dump file exists; use the correct path. Upload to a directory that exists on the server (e.g. `/opt/pst/`):

```powershell
scp -i C:\Users\<you>\.ssh\<your-key> .\local_dump.dump root@<vps-ip>:/opt/pst/
```

Restore procedures depend on your migration/backup strategy; see [DEPLOYMENT.md](./DEPLOYMENT.md) and backup scripts under `ops/` / `scripts/` if present.

---

## Subscription and tiers (manual DBA)

Stripe remains the source of truth for paid customers. Manual SQL updates to `users` are for **break-glass** or testing. See [BILLING_AND_TIERS.md](./BILLING_AND_TIERS.md) for how `subscription_tier` and `subscription_valid_until` interact with auth.

Example pattern (replace emails with real values; run in `psql`):

```sql
UPDATE users
SET subscription_tier = 'pro', subscription_valid_until = '2027-01-01'
WHERE email = 'user@example.com';
```

Deleting users has cascading effects; prefer Stripe Customer Portal or admin flows when possible.

---

## Troubleshooting quick hits

| Symptom | Likely cause |
|--------|----------------|
| `couldn't find env file: .../.env.prod` | Not in `/opt/pst`, or file missing |
| `fatal: not a git repository` | Current directory is not `/opt/pst` |
| `Permission denied (publickey)` | Wrong SSH key or user |
| `role "postgres" does not exist` | Using `-U postgres`; on this VPS use **`-U pst_prod`** (and `-d` from `POSTGRES_DB` in `.env.prod`) |
| `syntax error at or near "docker"` or `"SELECT"` inside `psql` | Pasted shell/SQL without `;`, or pasted a second statement before closing the first |
| Backend still runs old code after `git pull` | Did not **rebuild** the backend image (`build --no-cache backend` then `up -d --force-recreate backend`). Confirm with [Verify backend code inside the container](#verify-backend-code-inside-the-container-matches-git). |
| Many `WARN ... variable is not set` when running `docker compose` | Omitted `--env-file .env.prod` or not in `/opt/pst` |
| API returns **401** on protected routes after idle time; refresh fails in logs | Migrations not applied (`refresh_tokens` missing), refresh token **expired** (past `JWT_REFRESH_TOKEN_EXPIRES_SECONDS`), or user must sign in again after **password change/reset** (all refresh tokens revoked). Stale frontend image can also cause issues — rebuild `frontend` so `apiClient` uses `getSession()`-only refresh (see `docs/ARCHITECTURE.md`). |
| Users see **Session expired** with `RefreshAccessTokenError` | Refresh failed repeatedly (e.g. invalid/expired refresh token, or backend unreachable). Sign in again. Revoked-token **reuse** alone no longer revokes other devices; check logs and `JWT_*` TTLs in `.env.prod`. |
| DB / admin says **Pro** but UI still shows Free paywall | Compare **`GET /api/auth/me`** (Bearer) to the tier in the browser session | NextAuth cookie not updated after Stripe upgrade | Sign out and sign in, or wait for the periodic session refetch / access-token refresh (refresh response includes **`subscription_tier`**). If webhooks error in Sentry, redeploy backend with current `billing.py` (see `docs/BILLING_AND_TIERS.md`). |

---

## Related docs

- [DEPLOYMENT.md](./DEPLOYMENT.md) — full production bootstrap, TLS phases, `deploy.sh`, validation
- [ENV_REFERENCE.md](./ENV_REFERENCE.md) — all environment variables
- [ARCHITECTURE.md](./ARCHITECTURE.md) — system overview
- [BILLING_AND_TIERS.md](./BILLING_AND_TIERS.md) — Stripe and tier behavior
- [API_REFERENCE.md](./API_REFERENCE.md) — HTTP contracts
