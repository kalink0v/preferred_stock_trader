#!/usr/bin/env bash
set -euo pipefail

log() {
  printf '[backup][%s] %s\n' "$(date -u +'%Y-%m-%dT%H:%M:%SZ')" "$*"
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

require_cmd pg_dump
require_cmd gzip
require_cmd rclone

require_env PGHOST
require_env PGPORT
require_env PGDATABASE
require_env PGUSER
require_env PGPASSWORD
require_env BACKUP_REMOTE_PATH

BACKUP_LOCAL_DIR="${BACKUP_LOCAL_DIR:-/tmp/pst-backups}"
BACKUP_PREFIX="${BACKUP_PREFIX:-pst_db}"
BACKUP_RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"
BACKUP_KEEP_COUNT="${BACKUP_KEEP_COUNT:-30}"

mkdir -p "${BACKUP_LOCAL_DIR}"

timestamp="$(date -u +'%Y%m%d_%H%M%S')"
filename="${BACKUP_PREFIX}_${timestamp}.sql.gz"
archive_path="${BACKUP_LOCAL_DIR}/${filename}"

log "Starting pg_dump for database '${PGDATABASE}' at ${PGHOST}:${PGPORT}"
pg_dump \
  --host "${PGHOST}" \
  --port "${PGPORT}" \
  --username "${PGUSER}" \
  --dbname "${PGDATABASE}" \
  --no-owner \
  --no-privileges | gzip -9 > "${archive_path}"

log "Upload to remote: ${BACKUP_REMOTE_PATH}/${filename}"
rclone copyto "${archive_path}" "${BACKUP_REMOTE_PATH}/${filename}"

cutoff_epoch="$(date -u -d "${BACKUP_RETENTION_DAYS} days ago" +%s)"
to_prune=()
while IFS=';' read -r remote_name remote_modtime; do
  [[ -z "${remote_name}" ]] && continue
  [[ "${remote_name}" != ${BACKUP_PREFIX}_*.sql.gz ]] && continue
  file_epoch="$(date -u -d "${remote_modtime}" +%s || true)"
  if [[ -n "${file_epoch}" && "${file_epoch}" -lt "${cutoff_epoch}" ]]; then
    to_prune+=("${remote_name}")
  fi
done < <(rclone lsf "${BACKUP_REMOTE_PATH}" --files-only --format "pt")

for old_file in "${to_prune[@]}"; do
  log "Pruning old backup by age: ${old_file}"
  rclone deletefile "${BACKUP_REMOTE_PATH}/${old_file}"
done

mapfile -t backups_desc < <(
  rclone lsf "${BACKUP_REMOTE_PATH}" --files-only --format p \
    --include "${BACKUP_PREFIX}_*.sql.gz" | sort -r
)

if (( ${#backups_desc[@]} > BACKUP_KEEP_COUNT )); then
  for stale in "${backups_desc[@]:BACKUP_KEEP_COUNT}"; do
    log "Pruning old backup by count: ${stale}"
    rclone deletefile "${BACKUP_REMOTE_PATH}/${stale}"
  done
fi

log "Backup completed successfully: ${filename}"
