#!/usr/bin/env bash
# Runs the built application in the foreground.
set -euo pipefail
cd "$(dirname "$0")"
export HOST="${HOST:-127.0.0.1}"
export PORT="${PORT:-8000}"
export DATA_DIR="${DATA_DIR:-./data}"
if [ ! -f frontend/dist/index.html ]; then
  echo "frontend/dist is missing; run ./setup.sh first." >&2
  exit 1
fi
exec uv run --frozen --offline --no-sync uvicorn app.main:app_factory --factory \
  --host "$HOST" --port "$PORT"
