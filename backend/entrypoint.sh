#!/usr/bin/env bash
set -euo pipefail

echo "[entrypoint] running database migrations..."
# Retry migrations until Postgres is reachable (compose healthcheck usually
# handles ordering, but this is belt-and-suspenders on a busy box).
for attempt in $(seq 1 20); do
  if alembic upgrade head; then
    echo "[entrypoint] migrations applied."
    break
  fi
  echo "[entrypoint] migration attempt ${attempt} failed; retrying in 3s..."
  sleep 3
done

echo "[entrypoint] starting uvicorn..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers "${WEB_CONCURRENCY:-2}"
