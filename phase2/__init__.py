"""ChronoPLC Phase 2: Multi-PLC Simulation & Unified IDS Benchmark."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHASE2_DIR = ROOT / "phase2"
RUNS_P2 = ROOT / "runs_p2"
RESULTS_P2 = ROOT / "results_p2"

PERIOD_NS = 10_000_000
MS = 1_000_000
SEC = 1_000_000_000

RUNTIME_MATRIX = [
    {
        "id": "classicladder_bare",
        "label": "LinuxCNC ClassicLadder",
        "architecture": "Cyclic HAL Ladder",
        "mode": "bare",
        "protocol": "hal",
        "host": "127.0.0.1",
        "port": None,
        "holdout": False,
        "role": "v1 baseline",
    },
    {
        "id": "openplc_podman",
        "label": "OpenPLC v3 (Podman)",
        "architecture": "IEC 61131-3 ST",
        "mode": "podman",
        "protocol": "modbus_tcp",
        "host": "127.0.0.1",
        "port": 15020,
        "holdout": False,
        "role": "containerized",
    },
    {
        "id": "openplc_loaded",
        "label": "OpenPLC v3 (Loaded)",
        "architecture": "IEC 61131-3 ST",
        "mode": "podman_loaded",
        "protocol": "modbus_tcp",
        "host": "127.0.0.1",
        "port": 15022,
        "holdout": False,
        "role": "CPU-throttled edge",
    },
    {
        "id": "beremiz_bare",
        "label": "Beremiz / MatIEC (C)",
        "architecture": "Compiled ANSI C",
        "mode": "bare",
        "protocol": "modbus_tcp",
        "host": "127.0.0.1",
        "port": 15021,
        "holdout": False,
        "role": "native cyclic",
    },
    {
        "id": "forte_podman",
        "label": "4diac FORTE (IEC 61499)",
        "architecture": "Event-driven C++",
        "mode": "podman",
        "protocol": "fbdk_tcp",
        "host": "127.0.0.1",
        "port": 61499,
        "holdout": True,
        "role": "unseen holdout",
    },
]

RUNTIME_BY_ID = {r["id"]: r for r in RUNTIME_MATRIX}

SCENARIOS = ["normal", "delay", "drift", "stale", "conflict", "noise_shift", "net_jitter"]
