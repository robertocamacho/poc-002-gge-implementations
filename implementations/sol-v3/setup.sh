#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
uv sync --locked
uv run --locked python -m scripts.generate_contract --check
npm --prefix frontend ci --no-audit --no-fund
npm --prefix frontend run build
