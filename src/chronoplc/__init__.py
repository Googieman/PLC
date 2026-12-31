"""Local research environment for reproducible controller timing studies."""

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CFG = json.loads((ROOT / "configs/protocol.json").read_text())
RAW = ROOT / "recordings"
RUNS = Path(os.environ.get("CHRONO_RUNS", ROOT / "runs")).resolve()
RESULTS = Path(os.environ.get("CHRONO_RESULTS", ROOT / "results")).resolve()
PERIOD = CFG["period_ns"]
SEED = CFG["seed"]
MS = 1_000_000
SEC = 1000 * MS
