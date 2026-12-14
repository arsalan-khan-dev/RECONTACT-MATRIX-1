#!/bin/sh
set -eu

if [ "${APP_ENV:-}" = "test" ] || [ "${APP_ENV:-}" = "acceptance" ]; then
  echo "Verifying isolated runtime database identity..."
  python -m app.db.verify_database
fi

if [ "${1:-}" = "celery" ]; then
  if [ "${WORKER_ENABLED:-false}" != "true" ]; then
    echo "Celery worker disabled; set WORKER_ENABLED=true to enable the allowlisted worker."
    exit 0
  fi
  exec "$@"
fi

echo "Running database migrations..."
alembic upgrade head

echo "Starting FastAPI server..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
