#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python -m venv .venv
.venv/bin/python -m pip install --no-index -r requirements.txt
npm ci --offline --no-audit --no-fund
npm run build
