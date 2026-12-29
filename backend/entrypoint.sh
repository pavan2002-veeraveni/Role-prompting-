#!/bin/sh
set -eu

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  echo "[rolelab-api] Running database migrations..."
  python -m alembic upgrade head
fi

if [ "${RUN_SEED:-true}" = "true" ]; then
  echo "[rolelab-api] Seeding default personas (idempotent)..."
  python -m app.persistence.seed
fi

echo "[rolelab-api] Starting Uvicorn on ${API_HOST:-0.0.0.0}:${API_PORT:-8000}..."
exec uvicorn app.main:app \
  --host "${API_HOST:-0.0.0.0}" \
  --port "${API_PORT:-8000}" \
  --workers "${UVICORN_WORKERS:-1}" \
  --proxy-headers \
  --forwarded-allow-ips="${FORWARDED_ALLOW_IPS:-*}"
