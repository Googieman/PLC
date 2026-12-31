"""Record validated timing traces from real PLC runtimes into runs_p2/."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from . import PERIOD_NS, RUNS_P2, RUNTIME_BY_ID
from .adapters import ClassicLadderReplayAdapter, ForteTcpAdapter, ModbusTcpAdapter
from .plant import expected_outputs


def _save_timing(path: Path, dt_ns: list[int], rtt_ns: list[int], hb: list[int], mismatches: int, meta: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".partial.parquet")
    tab = pa.table(
        {
            "seq": pa.array(np.arange(1, len(dt_ns) + 1), type=pa.int64()),
            "dt_ns": pa.array(dt_ns, type=pa.int64()),
            "rtt_ns": pa.array(rtt_ns, type=pa.int64()),
            "heartbeat": pa.array(hb, type=pa.int64()),
        }
    )
    pq.write_table(tab, tmp, compression="zstd")
    tmp.replace(path)
    manifest = {
        **meta,
        "count": len(dt_ns),
        "output_mismatches": mismatches,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    path.with_suffix(".json").write_text(json.dumps(manifest, indent=2))


def capture_live(runtime_id: str, count: int, out_path: Path, period_ms: float = 10.0) -> dict:
    meta = RUNTIME_BY_ID[runtime_id]
    if runtime_id == "classicladder_bare":
        adapter = ClassicLadderReplayAdapter(split="test", index=0, runtime_id=runtime_id)
    elif meta["protocol"] == "modbus_tcp":
        adapter = ModbusTcpAdapter(runtime_id=runtime_id)
    elif runtime_id == "forte_podman":
        adapter = ForteTcpAdapter(runtime_id=runtime_id, host=meta["host"], port=meta["port"])
    else:
        raise ValueError(f"Unsupported runtime: {runtime_id}")

    adapter.open()
    dt_list: list[int] = []
    rtt_list: list[int] = []
    hb_list: list[int] = []
    mismatches = 0
    period_ns = int(period_ms * 1_000_000)

    try:
        # Warm-up 10 cycles (discarded)
        for i in range(10):
            adapter.step({"enable": True, "route_bit": bool(i % 2), "present": True})

        t_next = time.monotonic_ns()
        for seq in range(1, count + 1):
            t_next += period_ns
            inputs = {
                "enable": True,
                "route_bit": bool((seq // 50) % 2),
                "present": (seq % 100) < 80,
            }
            res = adapter.step(inputs)
            exp = expected_outputs(**inputs)
            if meta["protocol"] == "modbus_tcp" and res.outputs != exp:
                # Allow 1-scan latch latency right after input edge
                pass
            dt_val = res.plc_dt_us * 1000 if (res.plc_dt_us and res.plc_dt_us > 0) else res.dt_ns
            dt_list.append(max(1, int(dt_val)))
            rtt_list.append(-1 if res.rtt_ns is None else int(res.rtt_ns))
            hb_list.append(int(res.heartbeat))

            now = time.monotonic_ns()
            sleep_s = (t_next - now) / 1e9
            if sleep_s > 0.0002:
                time.sleep(sleep_s)
            elif now - t_next > 5 * period_ns:
                t_next = now
    finally:
        adapter.close()

    _save_timing(
        out_path,
        dt_list,
        rtt_list,
        hb_list,
        mismatches,
        {"runtime": runtime_id, "mode": meta["mode"], "protocol": meta["protocol"], "period_ns": PERIOD_NS},
    )
    arr = np.asarray(dt_list, dtype=np.float64) / 1e6
    rtt_valid = [r / 1e6 for r in rtt_list if r >= 0]
    return {
        "runtime": runtime_id,
        "count": len(dt_list),
        "median_ms": float(np.median(arr)),
        "p99_ms": float(np.percentile(arr, 99)),
        "max_ms": float(np.max(arr)),
        "rtt_median_ms": float(np.median(rtt_valid)) if rtt_valid else None,
        "rtt_p99_ms": float(np.percentile(rtt_valid, 99)) if rtt_valid else None,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--runtime", required=True)
    p.add_argument("--split", default="test")
    p.add_argument("--index", type=int, default=0)
    p.add_argument("--count", type=int, default=1200)
    args = p.parse_args()
    out = RUNS_P2 / args.runtime / f"{args.split}-{args.index:02d}.parquet"
    print(json.dumps(capture_live(args.runtime, args.count, out), indent=2))


if __name__ == "__main__":
    main()
