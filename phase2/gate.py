"""Explicit Go / No-Go Gate evaluating whether ONE unified IDS works on ALL PLCs."""

from __future__ import annotations

FA_LIMIT = 35.0
RECALL_LIMIT = 0.80
TRANSFER_MULT_LIMIT = 2.0
NOISE_FA_LIMIT = 100.0


def evaluate_gate(
    timing_rows: list[dict],
    same_rows: list[dict],
    transfer_rows: list[dict],
    noise_rows: list[dict],
    target_detector: str = "D4",
) -> dict:
    timing_map = {r["runtime"]: r for r in timing_rows}
    same_map = {r["runtime"]: r for r in same_rows if r["detector"] == target_detector}
    noise_map = {r["runtime"]: r for r in noise_rows if r["detector"] == target_detector}

    per_plc = []
    failing = []
    for rid, s in same_map.items():
        t = timing_map.get(rid, {})
        ns = noise_map.get(rid, {})
        # Worst-case cross-PLC transfer when tested ON this runtime (calibrated on any other PLC)
        cross = [
            r
            for r in transfer_rows
            if r["detector"] == target_detector and r["test_runtime"] == rid and r["cal_runtime"] != rid
        ]
        worst_cross_fa = max((r["fa1000"] for r in cross), default=s["fa1000"])
        worst_cross_src = max(cross, key=lambda r: r["fa1000"])["cal_runtime"] if cross else rid
        reasons = []
        if s["fa1000"] > FA_LIMIT:
            reasons.append(f"same-PLC FA/1k {s['fa1000']} > {FA_LIMIT}")
        if s["recall"] < RECALL_LIMIT:
            reasons.append(f"recall {s['recall']*100:.1f}% < {RECALL_LIMIT*100:.0f}%")
        transfer_cap = max(FA_LIMIT, TRANSFER_MULT_LIMIT * s["fa1000"])
        if cross and worst_cross_fa > transfer_cap:
            reasons.append(f"cross-PLC transfer FA/1k {worst_cross_fa} (from {worst_cross_src}) > {transfer_cap:.1f}")
        if ns and ns["fa1000"] > NOISE_FA_LIMIT:
            reasons.append(f"noise-shift FA/1k {ns['fa1000']} > {NOISE_FA_LIMIT}")

        passed = len(reasons) == 0
        if not passed:
            failing.append(rid)
        per_plc.append(
            {
                "runtime": rid,
                "label": s.get("label", rid),
                "holdout": bool(s.get("holdout", False)),
                "status": "PASS" if passed else "FAIL",
                "fa1000": s["fa1000"],
                "recall": s["recall"],
                "f1": s["f1"],
                "noise_fa1000": ns.get("fa1000"),
                "worst_cross_fa1000": worst_cross_fa,
                "worst_cross_src": worst_cross_src,
                "p99_ms": t.get("p99_ms"),
                "reasons": reasons,
            }
        )

    verdict = "PASS" if not failing and per_plc else "FAIL"
    return {
        "detector": target_detector,
        "verdict": verdict,
        "passed_count": len(per_plc) - len(failing),
        "total_count": len(per_plc),
        "failing_runtimes": failing,
        "criteria": {
            "fa1000_max": FA_LIMIT,
            "recall_min": RECALL_LIMIT,
            "transfer_mult_max": TRANSFER_MULT_LIMIT,
            "noise_shift_fa1000_max": NOISE_FA_LIMIT,
        },
        "per_plc": per_plc,
        "next_action": (
            f"Keep {target_detector} and proceed to stress tests / GRFICSv3 validation."
            if verdict == "PASS"
            else f"Redesign ONE unified adaptive IDS (D5) using non-holdout PLCs and re-test against frozen holdout."
        ),
    }
