"""Evaluate ONE unified IDS framework (ChronoPLC D1-D4 baseline) across ALL PLCs."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from . import MS, PERIOD_NS, RESULTS_P2, ROOT, RUNS_P2, RUNTIME_BY_ID, RUNTIME_MATRIX, SEC
from .gate import evaluate_gate
from .ids_v2 import AdaptiveMonitor
from .plant import SharedConveyor, truth_labels

sys.path.insert(0, str(ROOT / "src"))
from chronoplc.ids import Monitor, Motion, score  # noqa: E402
from chronoplc.timing import describe  # noqa: E402

EVAL_SCENARIOS = ["normal", "delay", "drift", "stale", "conflict"]
NOISE_SHIFT_MULT = 1.5
CAL_FALSE_FRAC = 0.01
DURATION_S = 30
REPEATS = 4


def _load_dt_rtt(runtime_id: str, split: str, idx: int) -> tuple[np.ndarray, np.ndarray | None]:
    """Load real recorded timing trace for a PLC runtime."""
    if runtime_id == "classicladder_bare":
        path = ROOT / "recordings" / f"{split}-{idx:02d}.csv"
        arr = np.loadtxt(path, skiprows=1, dtype=np.int64, delimiter=",", ndmin=2)
        return arr[:, 1], None

    p = RUNS_P2 / runtime_id / f"{split}-{idx:02d}.parquet"
    if not p.exists():
        # Fall back to index 0 trace slice when fewer splits exist
        p = RUNS_P2 / runtime_id / "test-00.parquet"
    if not p.exists():
        raise FileNotFoundError(f"No recorded trace for {runtime_id}: {p}")
    tab = pq.read_table(p)
    dt = tab["dt_ns"].to_numpy().astype(np.int64)
    rtt_raw = tab["rtt_ns"].to_numpy().astype(np.int64)
    rtt = rtt_raw[rtt_raw >= 0] if np.any(rtt_raw >= 0) else None
    return dt, rtt


def _available_runtimes() -> list[dict]:
    avail = []
    for meta in RUNTIME_MATRIX:
        rid = meta["id"]
        if rid == "classicladder_bare" or (RUNS_P2 / rid / "test-00.parquet").exists():
            avail.append(meta)
    return avail


def _tile_trace(dt: np.ndarray, need_ns: int, offset: int = 0) -> np.ndarray:
    rolled = np.roll(dt, -offset % len(dt)) if len(dt) else dt
    out = rolled
    while int(out.sum()) <= need_ns:
        out = np.concatenate([out, rolled])
    return out


def _simulate_obs(dt: np.ndarray, scenario: str, seed: int, duration_s: int, noise_mult: float = 1.0):
    plant = SharedConveyor(scenario, seed, duration_s, noise_mult=noise_mult)
    obs = []
    for step_dt in _tile_trace(dt, duration_s * SEC + SEC):
        batch, _ = plant.step(int(step_dt))
        obs.extend(batch)
        if plant.done:
            break
    return obs


def calibrate_on_plc(runtime_id: str, seed_base: int = 260000) -> dict:
    """Calibrate D1-D4 thresholds using ONLY clean calibration runs of `runtime_id`."""
    dt, _ = _load_dt_rtt(runtime_id, "cal", 0)
    peaks = []
    for j in range(3):
        m = Motion()
        mx = np.zeros((DURATION_S, 4))
        obs = _simulate_obs(_tile_trace(dt, DURATION_S * SEC, offset=j * 500), "normal", seed_base + j, DURATION_S)
        for t, i, op, x, _ in obs:
            if op == "position":
                f = m.read(t, i, x)
                if f:
                    mx[i - 1] = np.maximum(mx[i - 1], f)
        peaks.extend(mx)
    p = np.asarray(peaks)
    thresholds = {}
    for d in ("D1", "D2", "D3", "D4"):
        j = int(d in ("D2", "D4"))
        cols = [j, j + 2] if d in ("D3", "D4") else [j]
        dist = p[:, cols]
        scale = np.maximum(np.quantile(dist, 0.97, axis=0), 1e-9)
        combined = (dist / scale).max(axis=1)
        factor = np.quantile(combined, 1 - CAL_FALSE_FRAC, method="higher")
        cut = scale * factor
        thresholds[d] = {
            "rule": float(cut[0]),
            "score": float(cut[1]) if len(cols) > 1 else None,
            "calibration_alarms": int(np.any(dist > cut, axis=1).sum()),
            "parcels": len(p),
        }
    return thresholds


def evaluate_pair(thresholds: dict, target_runtime: str, noise_mult: float = 1.0, seed_base: int = 360000) -> dict:
    """Evaluate calibrated thresholds against `target_runtime`'s held-out test timing."""
    dt, _ = _load_dt_rtt(target_runtime, "test", 0)
    agg = {d: {"false": 0, "clean": 0, "detected": 0, "incidents": 0, "alerts": 0, "delays": []} for d in ("D1", "D2", "D3", "D4")}
    for rep in range(REPEATS):
        rep_dt = _tile_trace(dt, DURATION_S * SEC + SEC, offset=rep * 400)
        for sc in EVAL_SCENARIOS:
            obs = _simulate_obs(rep_dt, sc, seed_base + rep * 17, DURATION_S, noise_mult=noise_mult)
            events = Monitor(thresholds).run(obs, DURATION_S * SEC)
            truth = truth_labels(sc, DURATION_S)
            for d in agg:
                s = score(events, truth, DURATION_S, d)
                agg[d]["false"] += s["false"]
                agg[d]["clean"] += s["clean"]
                agg[d]["detected"] += s["detected"]
                agg[d]["incidents"] += s["incidents"]
                agg[d]["alerts"] += s["alerts"]
                if s["delay_ms"] is not None:
                    agg[d]["delays"].append(s["delay_ms"])
    out = {}
    for d, v in agg.items():
        hit, n, alerts, false, clean = v["detected"], v["incidents"], v["alerts"], v["false"], v["clean"]
        out[d] = {
            "fa1000": round(1000.0 * false / clean, 2) if clean else 0.0,
            "recall": round(hit / n, 4) if n else 0.0,
            "precision": round(hit / alerts, 4) if alerts else 0.0,
            "f1": round(2 * hit / (n + alerts), 4) if (n + alerts) else 0.0,
            "detected": hit,
            "incidents": n,
            "false": false,
            "clean": clean,
            "delay_ms": round(float(np.median(v["delays"])), 2) if v["delays"] else None,
        }
    return out


def evaluate_d5_on_plc(target_runtime: str, noise_mult: float = 1.0, seed_base: int = 360000) -> dict:
    """Evaluate single PLC-agnostic D5 AdaptiveMonitor (zero per-PLC calibration file)."""
    dt, _ = _load_dt_rtt(target_runtime, "test", 0)
    false = clean = hit = n = alerts = 0
    delays = []
    for rep in range(REPEATS):
        rep_dt = _tile_trace(dt, DURATION_S * SEC + SEC, offset=rep * 400)
        for sc in EVAL_SCENARIOS:
            obs = _simulate_obs(rep_dt, sc, seed_base + rep * 17, DURATION_S, noise_mult=noise_mult)
            events = AdaptiveMonitor().run(obs, DURATION_S * SEC)
            s = score(events, truth_labels(sc, DURATION_S), DURATION_S, "D5")
            false += s["false"]
            clean += s["clean"]
            hit += s["detected"]
            n += s["incidents"]
            alerts += s["alerts"]
            if s["delay_ms"] is not None:
                delays.append(s["delay_ms"])
    return {
        "fa1000": round(1000.0 * false / clean, 2) if clean else 0.0,
        "recall": round(hit / n, 4) if n else 0.0,
        "precision": round(hit / alerts, 4) if alerts else 0.0,
        "f1": round(2 * hit / (n + alerts), 4) if (n + alerts) else 0.0,
        "detected": hit,
        "incidents": n,
        "false": false,
        "clean": clean,
        "delay_ms": round(float(np.median(delays)), 2) if delays else None,
    }


def _write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def run_benchmark() -> dict:
    RESULTS_P2.mkdir(parents=True, exist_ok=True)
    runtimes = _available_runtimes()
    if not runtimes:
        raise RuntimeError("No Phase 2 PLC traces found. Capture runtimes first.")

    timing_rows = []
    calibrated = {}
    for meta in runtimes:
        rid = meta["id"]
        dt, rtt = _load_dt_rtt(rid, "test", 0)
        desc = describe(dt)
        timing_rows.append(
            {
                "runtime": rid,
                "label": meta["label"],
                "architecture": meta["architecture"],
                "mode": meta["mode"],
                "protocol": meta["protocol"],
                "holdout": meta["holdout"],
                "samples": len(dt),
                "median_ms": round(desc["median_ms"], 3),
                "p99_ms": round(desc["p99_ms"], 3),
                "max_ms": round(desc["max_ms"], 3),
                "jitter_ms": round(desc["jitter_ms"], 3),
                "lag1": round(desc["lag1"], 3) if desc["lag1"] is not None else None,
                "late_pct": round(desc["late_pct"], 2),
                "rtt_median_ms": round(float(np.median(rtt) / MS), 3) if rtt is not None and len(rtt) else None,
                "rtt_p99_ms": round(float(np.percentile(rtt, 99) / MS), 3) if rtt is not None and len(rtt) else None,
            }
        )
        calibrated[rid] = calibrate_on_plc(rid)

    same_rows = []
    noise_rows = []
    transfer_rows = []
    d5_same_rows = []
    d5_noise_rows = []
    d5_transfer_rows = []
    for src in runtimes:
        sid = src["id"]
        for dst in runtimes:
            did = dst["id"]
            res = evaluate_pair(calibrated[sid], did, noise_mult=1.0)
            for d in ("D1", "D2", "D3", "D4"):
                transfer_rows.append(
                    {"cal_runtime": sid, "test_runtime": did, "detector": d, **res[d]}
                )
            if sid == did:
                for d in ("D1", "D2", "D3", "D4"):
                    same_rows.append({"runtime": sid, "label": src["label"], "holdout": src["holdout"], "detector": d, **res[d]})
                nres = evaluate_pair(calibrated[sid], did, noise_mult=NOISE_SHIFT_MULT)
                for d in ("D1", "D2", "D3", "D4"):
                    noise_rows.append({"runtime": sid, "detector": d, **nres[d]})
        # Evaluate single unified PLC-agnostic D5 Adaptive Monitor
        d5_res = evaluate_d5_on_plc(sid, noise_mult=1.0)
        d5_nres = evaluate_d5_on_plc(sid, noise_mult=NOISE_SHIFT_MULT)
        d5_same_rows.append({"runtime": sid, "label": src["label"], "holdout": src["holdout"], "detector": "D5", **d5_res})
        d5_noise_rows.append({"runtime": sid, "detector": "D5", **d5_nres})
        for dst in runtimes:
            d5_transfer_rows.append({"cal_runtime": sid, "test_runtime": dst["id"], "detector": "D5", **d5_res})

    _write_csv(RESULTS_P2 / "timing_profiles.csv", timing_rows)
    _write_csv(RESULTS_P2 / "same_plc_scores.csv", same_rows)
    _write_csv(RESULTS_P2 / "noise_shift_scores.csv", noise_rows)
    _write_csv(RESULTS_P2 / "transfer_matrix.csv", transfer_rows)
    _write_csv(RESULTS_P2 / "d5_scores.csv", d5_same_rows)

    gate = evaluate_gate(timing_rows, same_rows, transfer_rows, noise_rows, target_detector="D4")
    gate_d5 = evaluate_gate(timing_rows, d5_same_rows, d5_transfer_rows, d5_noise_rows, target_detector="D5")
    summary = {
        "timing_profiles": timing_rows,
        "same_plc_scores": same_rows + d5_same_rows,
        "noise_shift_scores": noise_rows + d5_noise_rows,
        "transfer_matrix": transfer_rows + d5_transfer_rows,
        "thresholds": calibrated,
        "gate": gate,
        "gate_d5": gate_d5,
        "config": {
            "period_ns": PERIOD_NS,
            "duration_s": DURATION_S,
            "repeats": REPEATS,
            "noise_shift_mult": NOISE_SHIFT_MULT,
            "scenarios": EVAL_SCENARIOS,
            "cal_false_frac": CAL_FALSE_FRAC,
        },
    }
    (RESULTS_P2 / "benchmark.json").write_text(json.dumps(summary, indent=2))
    (RESULTS_P2 / "gate.json").write_text(json.dumps(gate, indent=2))
    (RESULTS_P2 / "gate_d5.json").write_text(json.dumps(gate_d5, indent=2))
    return summary


if __name__ == "__main__":
    s = run_benchmark()
    print("=== D4 BASELINE GATE ===")
    print(json.dumps(s["gate"], indent=2))
    print("=== D5 ADAPTIVE UNIFIED GATE ===")
    print(json.dumps(s["gate_d5"], indent=2))
