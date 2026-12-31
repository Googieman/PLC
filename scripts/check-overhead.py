"""Optional matched-duration check of HAL timing with and without recording."""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from plc import capture


def read_counter():
    begin = time.monotonic_ns()
    count = int(capture.hal("getp", "classicladder.0.s32out-00"))
    end = time.monotonic_ns()
    return count, (begin + end) // 2, end - begin


def compare():
    rows = []
    for full in [False, True, True, False, False, True]:
        with capture.setup(full):
            start, t0, read0 = read_counter()
            if full:
                list(capture.samples(400))
            else:
                time.sleep(4)
            end, t1, read1 = read_counter()
            capture.hal("stop")
            rows.append(
                {
                    "recording": full,
                    "updates": end - start,
                    "elapsed_ns": t1 - t0,
                    "ns_per_update": (t1 - t0) / (end - start),
                    "counter_read_ns": [read0, read1],
                    "peak_interval_ns": int(capture.hal("getp", "timedelta.0.max")),
                }
            )
    return rows


if __name__ == "__main__":
    print(json.dumps(compare(), indent=2))
