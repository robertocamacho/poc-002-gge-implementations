#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
export DATA_DIR="${DATA_DIR:-./data}"
exec .venv/bin/uvicorn app.api:create_app --factory --host "${HOST:-127.0.0.1}" --port "${PORT:-8000}" --no-access-log
