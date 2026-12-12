#!/usr/bin/env bash
# Installs backend + frontend dependencies (offline, from the configured caches) and builds the UI.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements-dev.txt

cd frontend
npm ci --no-audit --no-fund
npm run build
echo "Setup complete."
