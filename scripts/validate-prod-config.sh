#!/usr/bin/env bash
set -euo pipefail

log() {
  printf '[validate-prod-config][%s] %s\n' "$(date -u +'%Y-%m-%dT%H:%M:%SZ')" "$*"
}

fail() {
  log "ERROR: $*"
  exit 1
}

require_cmd() {
  local cmd="$1"
  if ! command -v "${cmd}" >/dev/null 2>&1; then
    fail "Missing required command: ${cmd}"
  fi
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_DIR}"

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
ENV_FILE="${ENV_FILE:-.env.prod}"
BACKUP_SCRIPT="${BACKUP_SCRIPT:-ops/backup/backup.sh}"
NGINX_CONFIG_GLOB="${NGINX_CONFIG_GLOB:-ops/nginx/*.conf}"

require_cmd docker
if ! docker compose version >/dev/null 2>&1; then
  fail "Docker Compose plugin is required (docker compose)."
fi

missing_files=()
[[ -f "${COMPOSE_FILE}" ]] || missing_files+=("${COMPOSE_FILE}")
[[ -f "${ENV_FILE}" ]] || missing_files+=("${ENV_FILE}")
[[ -f "${BACKUP_SCRIPT}" ]] || missing_files+=("${BACKUP_SCRIPT}")

if [[ ${#missing_files[@]} -gt 0 ]]; then
  for file in "${missing_files[@]}"; do
    log "Missing required file: ${file}"
  done
  fail "Required file checks failed."
fi

if ! compgen -G "${NGINX_CONFIG_GLOB}" >/dev/null; then
  fail "No nginx config files matched: ${NGINX_CONFIG_GLOB}"
fi

set -a
# shellcheck disable=SC1090
source "${ENV_FILE}"
set +a

required_vars=(
  POSTGRES_USER
  POSTGRES_PASSWORD
  POSTGRES_DB
  JWT_SECRET
  FMP_API_KEY
  FRED_API_KEY
  NEXTAUTH_SECRET
  NEXT_PUBLIC_API_URL
  ALLOWED_ORIGINS
  DOMAIN_NAME
  LETSENCRYPT_EMAIL
  BACKUP_REMOTE_PATH
  BACKUP_PREFIX
  BACKUP_KEEP_COUNT
)

missing_vars=()
for name in "${required_vars[@]}"; do
  if [[ -z "${!name:-}" ]]; then
    missing_vars+=("${name}")
  fi
done

if [[ ${#missing_vars[@]} -gt 0 ]]; then
  for name in "${missing_vars[@]}"; do
    log "Missing required env var: ${name}"
  done
  fail "Required env var checks failed."
fi

log "Validating docker compose config for ${COMPOSE_FILE}"
docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" config >/dev/null

log "All pre-deploy checks passed."
