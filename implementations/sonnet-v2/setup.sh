#!/usr/bin/env bash
# Installs dependencies from the offline package cache and builds the frontend.
set -euo pipefail
cd "$(dirname "$0")"
uv sync --frozen --offline
(cd frontend && npm ci --offline --no-audit --no-fund && npm run build)
