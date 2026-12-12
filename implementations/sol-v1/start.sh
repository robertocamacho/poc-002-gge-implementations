#!/usr/bin/env bash
set -euo pipefail
APP_ROOT="$(cd "$(dirname "$0")" && pwd)"
# Resolve a caller-supplied relative DATA_DIR before changing directories.
export DATA_DIR="$(realpath -m "${DATA_DIR:-./data}")"
cd "$APP_ROOT"
export PYTHONDONTWRITEBYTECODE=1
exec .venv/bin/python -m uvicorn backend.app:app --host "${HOST:-127.0.0.1}" --port "${PORT:-8000}"
