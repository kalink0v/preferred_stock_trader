#!/usr/bin/env bash
set -euo pipefail

log() {
  printf '[deploy][%s] %s\n' "$(date -u +'%Y-%m-%dT%H:%M:%SZ')" "$*"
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

load_env_file() {
  local env_file="$1"
  [[ -f "${env_file}" ]] || fail "Deploy env file not found: ${env_file}"

  set -a
  # shellcheck disable=SC1090
  source "${env_file}"
  set +a
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
DEPLOY_ENV_FILE="${DEPLOY_ENV_FILE:-${SCRIPT_DIR}/deploy.env}"

load_env_file "${DEPLOY_ENV_FILE}"

GIT_REMOTE="${GIT_REMOTE:-origin}"
GIT_BRANCH="${GIT_BRANCH:-main}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
APP_ENV_FILE="${APP_ENV_FILE:-.env.prod}"
IMAGE_STRATEGY="${IMAGE_STRATEGY:-build}" # build | pull
LOG_TAIL_LINES="${LOG_TAIL_LINES:-120}"
HEALTHCHECK_URL="${HEALTHCHECK_URL:-}"
COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-}"

require_cmd git
require_cmd docker

if ! docker compose version >/dev/null 2>&1; then
  fail "Docker Compose plugin is required (docker compose)."
fi

cd "${PROJECT_DIR}"

[[ -f "${COMPOSE_FILE}" ]] || fail "Compose file not found: ${COMPOSE_FILE}"
[[ -f "${APP_ENV_FILE}" ]] || fail "App env file not found: ${APP_ENV_FILE}"

compose_cmd=(docker compose -f "${COMPOSE_FILE}" --env-file "${APP_ENV_FILE}")
if [[ -n "${COMPOSE_PROJECT_NAME}" ]]; then
  compose_cmd+=(-p "${COMPOSE_PROJECT_NAME}")
fi

log "Pulling latest git changes from ${GIT_REMOTE}/${GIT_BRANCH}"
git fetch "${GIT_REMOTE}" "${GIT_BRANCH}"
git checkout "${GIT_BRANCH}"
git pull --ff-only "${GIT_REMOTE}" "${GIT_BRANCH}"

case "${IMAGE_STRATEGY}" in
  build)
    log "Building images (with --pull)"
    "${compose_cmd[@]}" build --pull
    ;;
  pull)
    log "Pulling images"
    "${compose_cmd[@]}" pull
    ;;
  *)
    fail "Invalid IMAGE_STRATEGY='${IMAGE_STRATEGY}'. Use 'build' or 'pull'."
    ;;
esac

log "Starting/updating stack"
"${compose_cmd[@]}" up -d --remove-orphans

log "Current service status"
"${compose_cmd[@]}" ps

if [[ -n "${HEALTHCHECK_URL}" ]]; then
  if command -v curl >/dev/null 2>&1; then
    log "Health check: ${HEALTHCHECK_URL}"
    if curl --fail --silent --show-error "${HEALTHCHECK_URL}" >/dev/null; then
      log "Health check passed"
    else
      fail "Health check failed"
    fi
  else
    log "Skipping health check; curl is not installed"
  fi
fi

log "Recent service logs (${LOG_TAIL_LINES} lines)"
"${compose_cmd[@]}" logs --tail "${LOG_TAIL_LINES}"

log "Deploy completed successfully"
