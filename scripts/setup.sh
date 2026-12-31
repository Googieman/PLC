#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
uv venv --allow-existing --python 3.12
uv pip sync --python .venv/bin/python requirements.txt
(cd web && npm ci && npm run build)
if ! command -v halcmd >/dev/null && [[ ! -x .localcnc/usr/bin/halcmd ]]; then
  echo "Replay is ready. For new live captures on x86_64 Linux, run scripts/bootstrap-linuxcnc.sh."
fi
