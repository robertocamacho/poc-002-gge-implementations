#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
test_data=$(mktemp -d)
trap 'rm -rf -- "$test_data"' EXIT
DATA_DIR="$test_data" HOST=127.0.0.1 PORT=8123 ./start.sh &
server_pid=$!
trap 'kill "$server_pid" 2>/dev/null || true; wait "$server_pid" 2>/dev/null || true; rm -rf -- "$test_data"' EXIT INT TERM
wait "$server_pid"
