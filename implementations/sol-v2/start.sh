#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
exec uv run --no-sync uvicorn backend.main:app --host "${HOST:-127.0.0.1}" --port "${PORT:-8000}"
