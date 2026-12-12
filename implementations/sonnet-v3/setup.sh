#!/usr/bin/env bash
# Installs the declared dependencies (offline, from the configured package caches) and builds the UI.
set -euo pipefail
cd "$(dirname -- "${BASH_SOURCE[0]}")"

uv sync --locked
(cd frontend && npm ci --no-audit --no-fund && npm run build)
