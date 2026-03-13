#!/usr/bin/env bash
set -euo pipefail

log() {
  printf '[restore-example][%s] %s\n' "$(date -u +'%Y-%m-%dT%H:%M:%SZ')" "$*"
}

require_env() {
  local name="$1"
  if [[ -z "${!name:-}" ]]; then
    log "Missing required env var: ${name}"
    exit 2
  fi
}

require_cmd() {
  local cmd="$1"
  if ! command -v "${cmd}" >/dev/null 2>&1; then
    log "Missing required command: ${cmd}"
    exit 2
  fi
}

require_cmd gzip
require_cmd psql

require_env RESTORE_BACKUP_FILE
require_env PGHOST
require_env PGPORT
require_env PGDATABASE
require_env PGUSER
require_env PGPASSWORD

if [[ ! -f "${RESTORE_BACKUP_FILE}" ]]; then
  log "Backup file not found: ${RESTORE_BACKUP_FILE}"
  exit 1
fi

log "Restoring ${RESTORE_BACKUP_FILE} into ${PGDATABASE} at ${PGHOST}:${PGPORT}"
gzip -dc "${RESTORE_BACKUP_FILE}" | psql \
  --host "${PGHOST}" \
  --port "${PGPORT}" \
  --username "${PGUSER}" \
  --dbname "${PGDATABASE}" \
  --set ON_ERROR_STOP=1

log "Running integrity checks..."
psql --host "${PGHOST}" --port "${PGPORT}" --username "${PGUSER}" --dbname "${PGDATABASE}" --tuples-only --no-align -c "SELECT 'securities=' || COUNT(*) FROM securities;"
psql --host "${PGHOST}" --port "${PGPORT}" --username "${PGUSER}" --dbname "${PGDATABASE}" --tuples-only --no-align -c "SELECT 'prices=' || COUNT(*) FROM prices;"
psql --host "${PGHOST}" --port "${PGPORT}" --username "${PGUSER}" --dbname "${PGDATABASE}" --tuples-only --no-align -c "SELECT 'calculated_metrics=' || COUNT(*) FROM calculated_metrics;"
psql --host "${PGHOST}" --port "${PGPORT}" --username "${PGUSER}" --dbname "${PGDATABASE}" --tuples-only --no-align -c "SELECT 'news_articles=' || COUNT(*) FROM news_articles;"

log "Restore example completed successfully."
