# Beta Deploy Runbook

Audience: single maintainer operating one production VPS for Beta.

## 1) Initial Server Setup

### 1.1 Provision and baseline hardening

- Use a US East/West VPS region (better scraper reliability).
- Install Docker Engine with `docker compose` plugin and Git.
- Create a non-root deploy user with Docker access.
- Open firewall ports:
  - `22/tcp` (SSH)
  - `80/tcp` (ACME challenge + redirect)
  - `443/tcp` (HTTPS)

### 1.2 Clone and prepare repo

```bash
sudo mkdir -p /opt/preferred-stock-trader
sudo chown -R "$USER":"$USER" /opt/preferred-stock-trader
git clone <repo-url> /opt/preferred-stock-trader
cd /opt/preferred-stock-trader
chmod +x scripts/*.sh
```

### 1.3 Create production env files

```bash
cp .env.prod .env.prod.local-template
cp scripts/deploy.env.example scripts/deploy.env
```

- Edit `.env.prod` with real secrets and production values.
- Edit `scripts/deploy.env` with non-secret deploy behavior:
  - `GIT_BRANCH`
  - `COMPOSE_FILE`
  - `APP_ENV_FILE`
  - `IMAGE_STRATEGY`
  - optional `HEALTHCHECK_URL`
- Never store plaintext secrets in `scripts/deploy.env`.

## 2) First-Time Deployment

### 2.1 Pre-deploy validation (required)

```bash
cd /opt/preferred-stock-trader
./scripts/validate-prod-config.sh
```

This validates:
- required env vars are set (names only, values never printed)
- required files exist (compose/env/backup/nginx)
- compose syntax is valid.

### 2.2 First deploy on server

```bash
cd /opt/preferred-stock-trader
./scripts/deploy.sh
```

Expected behavior:
- pulls latest code from configured branch
- builds/pulls images
- runs `docker compose ... up -d --remove-orphans`
- prints service status + recent logs
- exits non-zero on failure.

## 3) DNS + TLS Bootstrap

### 3.1 DNS prerequisites

Create records before cert issuance:
- `A`: `<your-domain>` -> `<vps-ipv4>`
- Optional `AAAA`: `<your-domain>` -> `<vps-ipv6>`

Verify propagation from your machine:

```bash
dig +short your-domain.com
dig +short www.your-domain.com
```

### 3.2 Bootstrap certificates

After `.env.prod` is populated:

```bash
cd /opt/preferred-stock-trader
./scripts/init-letsencrypt.sh
docker compose --env-file .env.prod --profile tls -f docker-compose.prod.yml up -d
```

Verify:

```bash
curl -I https://your-domain.com/health
curl -I https://your-domain.com/api/test
```

## 4) Deploying Updates

### 4.1 From VPS (authoritative path)

```bash
cd /opt/preferred-stock-trader
./scripts/validate-prod-config.sh
./scripts/deploy.sh
```

### 4.2 From local machine (optional wrapper)

```bash
./scripts/deploy-remote.sh user@your-vps-host
```

Optional env overrides:
- `DEPLOY_REMOTE_PROJECT_DIR` (default `/opt/preferred-stock-trader`)
- `DEPLOY_REMOTE_PORT` (default `22`)
- `DEPLOY_REMOTE_ENV_FILE` (if not using remote default).

## 5) Rollback Procedure

Use this when deploy is unhealthy after release.

### 5.1 Roll back git revision

```bash
cd /opt/preferred-stock-trader
git log --oneline -n 10
git checkout <last-known-good-sha>
./scripts/deploy.sh
```

### 5.2 Pin-and-run fallback

If you want to avoid git state churn during incident response:
- keep a local note of the last known-good SHA
- deploy that SHA directly
- after recovery, reconcile branch state in daylight hours.

### 5.3 Post-rollback checks

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod ps
curl -fsS https://your-domain.com/health
```

## 6) Restore From Backup

Use this for restore drills and incident recovery. Backups are compressed SQL (`*.sql.gz`).

### 6.1 Required inputs

- Backup object path (`BACKUP_REMOTE_PATH`) and file name
- Fresh target Postgres DB instance
- DB credentials for restore target.

### 6.2 Download object

```bash
rclone copyto "remote:bucket/pst-backups/pst_db_YYYYMMDD_HHMMSS.sql.gz" "/tmp/pst_restore.sql.gz"
```

### 6.3 Create fresh DB

```bash
createdb -h <host> -p <port> -U <user> <restore_db_name>
```

### 6.4 Restore

```bash
gunzip -c /tmp/pst_restore.sql.gz | psql -h <host> -p <port> -U <user> -d <restore_db_name>
```

Optional helper:

```bash
./ops/backup/restore-example.sh
```

### 6.5 Integrity and app checks (mandatory)

```sql
SELECT COUNT(*) FROM securities;
SELECT COUNT(*) FROM prices;
SELECT COUNT(*) FROM calculated_metrics;
SELECT COUNT(*) FROM news_articles;
SELECT version_num FROM alembic_version;
```

Then verify app health against restored DB:

```bash
curl -i http://127.0.0.1:8000/health
```

Expected: HTTP `200` with `{"status":"ok"}`.

## 7) Routine Ops: Logs, Health, Restarts

### Health checks

```bash
curl -fsS https://your-domain.com/health
curl -fsS https://your-domain.com/api/test
```

### Service status and logs

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod ps
docker compose -f docker-compose.prod.yml --env-file .env.prod logs --tail 200
docker compose -f docker-compose.prod.yml --env-file .env.prod logs -f backend
```

### Targeted restarts

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod restart backend
docker compose -f docker-compose.prod.yml --env-file .env.prod restart nginx
```

## 8) Troubleshooting Matrix

| Symptom | Fast checks | Likely cause | Action |
|---|---|---|---|
| DB down / API 500 | `docker compose ps`, backend logs, postgres logs | Postgres container unhealthy, bad DB creds, migration lock | Restart postgres; verify `.env.prod` DB vars; rerun `./scripts/deploy.sh` and inspect migration output |
| Certbot/TLS bootstrap fails | `docker compose logs certbot nginx`, `dig +short` | DNS not propagated, ports 80/443 blocked, bad domain/email vars | Fix DNS/firewall; verify `DOMAIN_NAME` + `LETSENCRYPT_EMAIL`; rerun `./scripts/init-letsencrypt.sh` |
| Scraper job failure | backend job logs, network reachability | Upstream site blocking/changed HTML, region instability, browser dependency issue | Retry from US region; verify Playwright/browser deps in image; inspect selector/network errors |
| Migration fail at deploy | deploy logs show alembic error | Bad migration script, schema drift, missing env var | Stop release; rollback to last known good SHA; fix migration in branch; redeploy |

## 9) Migration Gate Reminder

- Production backend must start via `backend/scripts/start.sh`.
- `start.sh` runs `alembic upgrade head` before app startup.
- Do not override backend `entrypoint`/`command` in prod compose.

## 10) Restore Drill Record (T2.4.4)

- **Date:** 2026-03-13
- **Environment:** local Docker restore drill
- **Source backup artifact:** `ops/backup/restore_drill.sql.gz` (from `pst_postgres`)
- **Fresh restore target:** `postgres:16` container `pst_restore_drill`, DB `pst_restore_drill` on port `55433`
- **Restore command outcome:** success (schema + data restored)
- **Integrity checks:** `securities=691`, `prices=621`, `calculated_metrics=691`, `news_articles=6995`
- **App validation:** backend against restored DB returned `/health` = `200`

This satisfies restore verification for Beta readiness.
