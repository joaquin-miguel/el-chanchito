#!/bin/sh
# API container entrypoint.
#
# - Local Docker Compose leaves RUN_MIGRATIONS_ON_STARTUP=false (the dedicated
#   `migrate` service runs Alembic with the least-privilege `chanchito_migrator` role).
# - Cloud PaaS (e.g. Render free tier) sets RUN_MIGRATIONS_ON_STARTUP=true so every
#   deploy applies pending Alembic migrations automatically before serving traffic.
set -eu

if [ "${RUN_MIGRATIONS_ON_STARTUP:-false}" = "true" ]; then
    echo "[api] Running Alembic migrations..."
    alembic upgrade head
fi

exec uvicorn api.main:app --host 0.0.0.0 --port "${PORT:-8000}"

