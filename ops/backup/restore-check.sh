#!/usr/bin/env bash
set -euo pipefail

log() {
  printf '[restore-check][%s] %s\n' "$(date -u +'%Y-%m-%dT%H:%M:%SZ')" "$*"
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

require_cmd rclone
require_cmd gzip

require_env BACKUP_REMOTE_PATH

BACKUP_PREFIX="${BACKUP_PREFIX:-pst_db}"
WORK_DIR="${WORK_DIR:-/tmp/pst-restore-check}"
mkdir -p "${WORK_DIR}"

latest="$(
  rclone lsf "${BACKUP_REMOTE_PATH}" --files-only --format p \
    --include "${BACKUP_PREFIX}_*.sql.gz" | sort -r | head -n 1
)"

if [[ -z "${latest}" ]]; then
  log "No backup files found at ${BACKUP_REMOTE_PATH}"
  exit 1
fi

target="${WORK_DIR}/${latest}"
log "Downloading latest backup: ${latest}"
rclone copyto "${BACKUP_REMOTE_PATH}/${latest}" "${target}"

log "Verifying gzip archive integrity..."
gzip -t "${target}"

log "Restore-check passed for ${latest}"
