#!/usr/bin/env bash
# Runs the built application in the foreground at http://$HOST:$PORT (defaults 127.0.0.1:8000).
# All mutable data lives under $DATA_DIR (default ./data relative to the working directory).
set -euo pipefail

export DATA_DIR
DATA_DIR=$(realpath -m -- "${DATA_DIR:-./data}")
cd "$(dirname -- "${BASH_SOURCE[0]}")"

if [[ ! -f frontend/dist/index.html ]]; then
  echo "The UI is not built. Run ./setup.sh first." >&2
  exit 1
fi

exec uv run --no-sync uvicorn backend.app:create_app --factory \
  --host "${HOST:-127.0.0.1}" --port "${PORT:-8000}"
