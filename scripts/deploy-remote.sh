#!/usr/bin/env bash
set -euo pipefail

log() {
  printf '[deploy-remote][%s] %s\n' "$(date -u +'%Y-%m-%dT%H:%M:%SZ')" "$*"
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

usage() {
  cat <<'EOF'
Usage:
  scripts/deploy-remote.sh [user@]host

Environment overrides:
  DEPLOY_REMOTE_HOST        SSH host (used when positional host is omitted)
  DEPLOY_REMOTE_USER        SSH user (optional if host already includes user@)
  DEPLOY_REMOTE_PORT        SSH port (default: 22)
  DEPLOY_REMOTE_PROJECT_DIR Remote repo path (default: /opt/preferred-stock-trader)
  DEPLOY_REMOTE_SCRIPT      Remote deploy script path (default: scripts/deploy.sh)
  DEPLOY_REMOTE_ENV_FILE    Optional remote deploy env file passed as DEPLOY_ENV_FILE
EOF
}

require_cmd ssh

host_arg="${1:-}"
if [[ "${host_arg}" == "-h" || "${host_arg}" == "--help" ]]; then
  usage
  exit 0
fi

ssh_host="${host_arg:-${DEPLOY_REMOTE_HOST:-}}"
[[ -n "${ssh_host}" ]] || fail "Missing remote host. Provide [user@]host or set DEPLOY_REMOTE_HOST."

ssh_user="${DEPLOY_REMOTE_USER:-}"
ssh_port="${DEPLOY_REMOTE_PORT:-22}"
remote_project_dir="${DEPLOY_REMOTE_PROJECT_DIR:-/opt/preferred-stock-trader}"
remote_deploy_script="${DEPLOY_REMOTE_SCRIPT:-scripts/deploy.sh}"
remote_deploy_env_file="${DEPLOY_REMOTE_ENV_FILE:-}"

ssh_target="${ssh_host}"
if [[ -n "${ssh_user}" && "${ssh_host}" != *"@"* ]]; then
  ssh_target="${ssh_user}@${ssh_host}"
fi

log "Connecting to ${ssh_target}:${ssh_port}"
log "Running remote deploy script: ${remote_project_dir}/${remote_deploy_script}"

ssh -p "${ssh_port}" "${ssh_target}" "bash -s" -- "${remote_project_dir}" "${remote_deploy_script}" "${remote_deploy_env_file}" <<'EOF'
set -euo pipefail

project_dir="$1"
deploy_script="$2"
deploy_env_file="$3"

cd "${project_dir}"

if [[ -n "${deploy_env_file}" ]]; then
  DEPLOY_ENV_FILE="${deploy_env_file}" bash "${deploy_script}"
else
  bash "${deploy_script}"
fi
EOF

log "Remote deploy completed successfully"
