# Beta Deploy Runbook

## DNS and Region Prerequisites

- Use a US East or US West VPS region for better reliability of First Trust scraping.
- Create DNS records before certificate issuance:
  - `A` record: `<your-domain>` -> `<vps-ipv4>`
  - Optional `AAAA` record: `<your-domain>` -> `<vps-ipv6>`
- Open firewall ports:
  - `22/tcp` for SSH
  - `80/tcp` for ACME HTTP challenge and redirect
  - `443/tcp` for production HTTPS

### Verify DNS Before Certbot

Run these from your machine before `scripts/init-letsencrypt.sh`:

```bash
dig +short your-domain.com
dig +short www.your-domain.com
```

Both hostnames should resolve to your VPS IP(s). Do not run certbot until DNS propagation is complete.

## Migration Gate Requirement

- Production backend startup must always run through `backend/scripts/start.sh`.
- `start.sh` runs `alembic upgrade head` before Uvicorn.
- Do not override backend `entrypoint` or `command` in production, or migrations can be skipped.

## TLS Bootstrap

After `.env.prod` is populated:

```bash
./scripts/init-letsencrypt.sh
docker compose --env-file .env.prod --profile tls -f docker-compose.prod.yml up -d
```

Verify:

```bash
curl -I https://your-domain.com/health
curl -I https://your-domain.com/api/test
```

## Backup Restore Procedure (T2.4.4)

Use this process for restore drills and incident recovery. Backups are generated as compressed SQL (`*.sql.gz`).

### Required inputs

- Backup object location (`BACKUP_REMOTE_PATH`) and object name (for example: `pst_db_20260313_081500.sql.gz`)
- Target restore PostgreSQL instance (must be fresh/empty)
- DB credentials for target restore instance

### 1) Download backup object from remote storage

```bash
rclone copyto "remote:bucket/pst-backups/pst_db_YYYYMMDD_HHMMSS.sql.gz" "/tmp/pst_restore.sql.gz"
```

### 2) Create fresh restore database

```bash
createdb -h <host> -p <port> -U <user> <restore_db_name>
```

If `createdb` is not available locally, run the equivalent SQL:

```sql
CREATE DATABASE <restore_db_name>;
```

### 3) Restore data

```bash
gunzip -c /tmp/pst_restore.sql.gz | psql -h <host> -p <port> -U <user> -d <restore_db_name>
```

Optional helper script:

```bash
./ops/backup/restore-example.sh
```

### 4) Integrity checks (mandatory)

Run at least these table checks after restore:

```sql
SELECT COUNT(*) FROM securities;
SELECT COUNT(*) FROM prices;
SELECT COUNT(*) FROM calculated_metrics;
SELECT COUNT(*) FROM news_articles;
```

Also verify schema state:

```sql
SELECT version_num FROM alembic_version;
```

### 5) App startup validation against restored DB

Point backend `DATABASE_URL` at the restored database and verify health endpoint:

```bash
curl -i http://127.0.0.1:8000/health
```

Expected: HTTP 200 with `{"status":"ok"}`.

## Restore Drill Record

- **Date:** 2026-03-13
- **Environment:** local Docker restore drill
- **Source backup artifact:** `ops/backup/restore_drill.sql.gz` (generated from `pst_postgres`)
- **Fresh restore target:** `postgres:16` container `pst_restore_drill`, DB `pst_restore_drill` on port `55433`
- **Restore command outcome:** success (schema + data created, no SQL errors)
- **Integrity checks:**
  - `securities=691`
  - `prices=621`
  - `calculated_metrics=691`
  - `news_articles=6995`
- **App validation:** backend started against restored DB and `/health` returned `200`

This satisfies T2.4.4 verification: restore completed and app startup was confirmed against restored data.
