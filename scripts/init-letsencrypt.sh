#!/usr/bin/env bash
set -euo pipefail

ENV_FILE="${1:-.env.prod}"
COMPOSE_FILE="${2:-docker-compose.prod.yml}"

if ! command -v docker >/dev/null 2>&1; then
  echo "docker is required but was not found in PATH."
  exit 1
fi

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "Missing env file: ${ENV_FILE}"
  echo "Copy .env.prod.example to ${ENV_FILE} and fill real values first."
  exit 1
fi

set -a
# shellcheck disable=SC1090
source "${ENV_FILE}"
set +a

if [[ -z "${DOMAIN_NAME:-}" || -z "${LETSENCRYPT_EMAIL:-}" ]]; then
  echo "DOMAIN_NAME and LETSENCRYPT_EMAIL must be set in ${ENV_FILE}"
  exit 1
fi

echo "[1/5] Starting bootstrap stack (HTTP challenge mode)..."
docker compose --env-file "${ENV_FILE}" --profile bootstrap -f "${COMPOSE_FILE}" \
  up -d postgres redis backend frontend nginx_bootstrap

echo "[2/5] Requesting initial certificate for ${DOMAIN_NAME}..."
docker compose --env-file "${ENV_FILE}" --profile bootstrap -f "${COMPOSE_FILE}" \
  run --rm certbot_init

echo "[3/5] Stopping bootstrap nginx..."
docker compose --env-file "${ENV_FILE}" --profile bootstrap -f "${COMPOSE_FILE}" \
  rm -sf nginx_bootstrap

echo "[4/5] Starting TLS nginx + renewal loop..."
docker compose --env-file "${ENV_FILE}" --profile tls -f "${COMPOSE_FILE}" \
  up -d nginx certbot_renew

echo "[5/5] Running renewal dry-run check..."
docker compose --env-file "${ENV_FILE}" --profile tls -f "${COMPOSE_FILE}" \
  run --rm certbot_dry_run

echo "TLS bootstrap complete."
echo "Validate with:"
echo "  curl -I https://${DOMAIN_NAME}/health"
echo "  curl -I https://${DOMAIN_NAME}/api/test"
