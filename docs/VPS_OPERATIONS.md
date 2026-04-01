# VPS operations runbook

> Last updated: April 2026 (auth refresh troubleshooting; stale refresh no longer mass-revokes)

Day-to-day commands for operating **Preferred Stock Trader** on the production VPS (Docker Compose, Git, PostgreSQL, logs). This complements [DEPLOYMENT.md](./DEPLOYMENT.md) (first-time deploy, TLS bootstrap, scripts) and [ENV_REFERENCE.md](./ENV_REFERENCE.md) (environment variables).

**Audience:** you and automation agents with SSH access to the server.

---

## Mental model

| Concept | Production on this VPS |
|--------|-------------------------|
| **App root** | `/opt/pst` — Git repo, `docker-compose.prod.yml`, `.env.prod` |
| **Compose project** | Default project name prefixes containers (e.g. `pst-postgres-1`, `pst-backend-1`) |
| **Stack** | PostgreSQL 16, Redis 7, FastAPI backend, Next.js frontend, Nginx + Certbot (TLS profile) |
| **Config** | Never commit `.env.prod`; paths are relative to **current working directory** |

If `docker compose` reports `couldn't find env file: .../.env.prod`, you are not in `/opt/pst` (or the file is missing there).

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
docker compose --env-file .env.prod -f docker-compose.prod.yml <subcommand>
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
   - **Backend only** (Python, billing, jobs): rebuild and recreate the backend container:

     ```bash
     docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --build backend
     ```

     For a clean recreate without cache concerns:

     ```bash
     docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --build --force-recreate backend
     ```

   - **Frontend + backend** (e.g. API URL, billing UI, shared changes): rebuild both; include `--profile tls` if your standard production `up` uses it:

     ```bash
     docker compose --env-file .env.prod --profile tls -f docker-compose.prod.yml up -d --build frontend --force-recreate backend
     ```

**Note:** `git pull` alone does not change running containers until images are rebuilt and services recreated. Alembic runs on backend startup via `backend/scripts/start.sh` ([DEPLOYMENT.md](./DEPLOYMENT.md)).

---

## PostgreSQL (inside Docker)

### Interactive `psql`

Database name and role are defined in `.env.prod` (`POSTGRES_DB`, `POSTGRES_USER`). Example session (adjust `-U` and database name to match your `.env.prod`):

```bash
cd /opt/pst
docker compose --env-file .env.prod -f docker-compose.prod.yml exec postgres psql -U <POSTGRES_USER> -d <POSTGRES_DB>
```

### One-shot SQL from the host

Pass the **same** user/database you use interactively. Do **not** rely on host-shell defaults like `${POSTGRES_USER:-postgres}` unless that matches the actual role created in Postgres (a role named `postgres` will not exist if you only created a custom user).

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml exec -T postgres \
  psql -U <POSTGRES_USER> -d <POSTGRES_DB> -c "SELECT 1;"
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
| `role "postgres" does not exist` | Using `-U postgres` when the DB was created with a custom `POSTGRES_USER` |
| `syntax error at or near "docker"` or `"SELECT"` inside `psql` | Pasted shell/SQL without `;`, or pasted a second statement before closing the first |
| Backend still runs old code after `git pull` | Did not `docker compose ... up --build` for `backend` (and `frontend` if UI/env changed) |
| API returns **401** on protected routes after idle time; refresh fails in logs | Migrations not applied (`refresh_tokens` missing), refresh token **expired** (past `JWT_REFRESH_TOKEN_EXPIRES_SECONDS`), or user must sign in again after **password change/reset** (all refresh tokens revoked). Stale frontend image can also cause issues — rebuild `frontend` so `apiClient` uses `getSession()`-only refresh (see `docs/ARCHITECTURE.md`). |
| Users see **Session expired** with `RefreshAccessTokenError` | Refresh failed repeatedly (e.g. invalid/expired refresh token, or backend unreachable). Sign in again. Revoked-token **reuse** alone no longer revokes other devices; check logs and `JWT_*` TTLs in `.env.prod`. |

---

## Related docs

- [DEPLOYMENT.md](./DEPLOYMENT.md) — full production bootstrap, TLS phases, `deploy.sh`, validation
- [ENV_REFERENCE.md](./ENV_REFERENCE.md) — all environment variables
- [ARCHITECTURE.md](./ARCHITECTURE.md) — system overview
- [BILLING_AND_TIERS.md](./BILLING_AND_TIERS.md) — Stripe and tier behavior
- [API_REFERENCE.md](./API_REFERENCE.md) — HTTP contracts
