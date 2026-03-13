#!/usr/bin/env bash
set -euo pipefail

echo "[start] Running database migrations..."
alembic upgrade head

echo "[start] Starting Uvicorn..."
exec uvicorn main:app --host 0.0.0.0 --port "${PORT:-8000}"
