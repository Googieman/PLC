#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -e web/dist/index.html ]] || (cd web && npm ci && npm run build)
[[ -f "${CHRONO_RUNS:-runs}/study.json" ]] || ./chrono calibrate
./chrono worker &
worker=$!
./chrono serve --port "${PORT:-8765}" &
server=$!
trap 'kill -TERM "$server" "$worker" 2>/dev/null || true; wait || true' EXIT
wait -n "$worker" "$server"
