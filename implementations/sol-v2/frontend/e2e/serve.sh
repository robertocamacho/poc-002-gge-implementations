#!/usr/bin/env bash
set -euo pipefail
TASK_TEST_DATA="$(mktemp -d)"
trap 'rm -rf "$TASK_TEST_DATA"' EXIT
cd ..
HOST=127.0.0.1 PORT=8765 DATA_DIR="$TASK_TEST_DATA" ./start.sh &
TASK_SERVER_PID=$!
trap 'kill "$TASK_SERVER_PID" 2>/dev/null || true; wait "$TASK_SERVER_PID" 2>/dev/null || true; rm -rf "$TASK_TEST_DATA"' EXIT
wait "$TASK_SERVER_PID"
