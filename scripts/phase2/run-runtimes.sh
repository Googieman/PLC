#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PID_DIR="$ROOT/runs_p2/pids"
mkdir -p "$PID_DIR"

start_all() {
  # 1. Beremiz / MatIEC native C runtime on 127.0.0.1:15021
  if [[ ! -f "$PID_DIR/beremiz.pid" ]] || ! kill -0 "$(cat "$PID_DIR/beremiz.pid")" 2>/dev/null; then
    nohup "$ROOT/phase2/runtimes/beremiz_plc" 15021 10000000 >"$PID_DIR/beremiz.log" 2>&1 &
    echo $! >"$PID_DIR/beremiz.pid"
  fi

  # 2. Eclipse 4diac FORTE 3.0 IEC 61499 runtime on 127.0.0.1:61499
  if [[ ! -f "$PID_DIR/forte.pid" ]] || ! kill -0 "$(cat "$PID_DIR/forte.pid")" 2>/dev/null; then
    nohup "$ROOT/phase2/vendor/4diac-forte/bin/posix/forte" -c 127.0.0.1:61499 >"$PID_DIR/forte.log" 2>&1 &
    echo $! >"$PID_DIR/forte.pid"
  fi

  # 3. OpenPLC v3 Podman containers (idle + CPU-throttled) if image built
  if podman image exists openplc-p2:local 2>/dev/null; then
    podman ps --format '{{.Names}}' | grep -qx 'chronoplc-openplc' || \
      podman run -d --rm --name chronoplc-openplc -p 127.0.0.1:15020:502 -p 127.0.0.1:18080:8080 openplc-p2:local >/dev/null
    podman ps --format '{{.Names}}' | grep -qx 'chronoplc-openplc-loaded' || \
      podman run -d --rm --name chronoplc-openplc-loaded --cpus=0.5 -p 127.0.0.1:15022:502 -p 127.0.0.1:18082:8080 openplc-p2:local >/dev/null
  fi
}

stop_all() {
  for name in beremiz forte; do
    if [[ -f "$PID_DIR/$name.pid" ]]; then
      kill "$(cat "$PID_DIR/$name.pid")" 2>/dev/null || true
      rm -f "$PID_DIR/$name.pid"
    fi
  done
  podman stop chronoplc-openplc chronoplc-openplc-loaded >/dev/null 2>&1 || true
}

status_all() {
  for name in beremiz forte; do
    if [[ -f "$PID_DIR/$name.pid" ]] && kill -0 "$(cat "$PID_DIR/$name.pid")" 2>/dev/null; then
      echo "$name: running (pid $(cat "$PID_DIR/$name.pid"))"
    else
      echo "$name: stopped"
    fi
  done
  podman ps --filter name=chronoplc-openplc --format '{{.Names}}: {{.Status}}' 2>/dev/null || true
}

case "${1:-status}" in
  start) start_all; status_all ;;
  stop) stop_all; status_all ;;
  status) status_all ;;
  *) echo "Usage: $0 {start|stop|status}" >&2; exit 1 ;;
esac
