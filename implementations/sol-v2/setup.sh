#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
uv sync --frozen
npm ci --prefix frontend
npm run build --prefix frontend
