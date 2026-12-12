#!/usr/bin/env bash
# Starts the built application on a throw-away data directory for the end-to-end tests.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
export DATA_DIR="$(mktemp -d)/data"
exec "$here/../../start.sh"
