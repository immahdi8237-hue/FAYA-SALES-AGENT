#!/bin/sh
# FAYA Sales Agent backend entrypoint:
#   1. apply database migrations (alembic upgrade head)
#   2. start the API (the app lifespan seeds defaults and starts the scheduler)
set -e

echo "[entrypoint] Applying database migrations..."
if alembic upgrade head; then
    echo "[entrypoint] Migrations applied."
else
    echo "[entrypoint] WARNING: alembic upgrade failed; the app will fall back to create_all on startup."
fi

echo "[entrypoint] Starting FAYA Sales Agent API on :8000 ..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers "${FAYA_UVICORN_WORKERS:-1}"
