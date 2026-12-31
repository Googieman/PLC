"""Recreate published observations and compare scores in an isolated directory."""

import argparse
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]


def reproduce(full):
    from chronoplc import CFG, RUNS, storage
    from chronoplc.analysis import analyse
    from chronoplc.runner import audit, plan, setup_study, work

    reference = ROOT / "results"
    study = setup_study()
    if study != storage.load(reference / "study.json"):
        raise ValueError("Input checksums, calibration or timing fit differ from the publication")
    example = ROOT / "examples/demo"
    meta = storage.load(example / "manifest.json")
    events = audit(example, meta["run"])
    print(f"Replayed demo with {len(events)} decisions across four detectors and the bin check.")
    storage.init()
    storage.write(RUNS / "study.json", study)
    n = CFG["traces_per_split"] if full else 1
    batch = storage.enqueue(plan("study", CFG["models"], CFG["scenarios"], n))
    work(once=True)
    rows = []
    for run in storage.runs(batch["batch"]):
        if run["status"] != "complete":
            raise RuntimeError(run["note"])
        for d, score in json.loads(run["summary"])["scores"].items():
            rows.append(
                {key: run[key] for key in ("model", "scenario", "rep")} | {"detector": d} | score
            )
    keys = ["model", "detector", "rep", "scenario"]
    expected = pd.read_csv(reference / "evaluations.csv")
    expected = expected[expected.rep < n].set_index(keys).sort_index()
    actual = pd.DataFrame(rows).set_index(keys).sort_index()
    pd.testing.assert_frame_equal(
        expected, actual, check_dtype=False, check_exact=False, rtol=1e-8, atol=1e-10
    )
    print(f"Matched all metrics for {len(actual)} detector evaluations.")
    if full:
        from chronoplc import RESULTS

        analyse(batch["batch"])
        for path in sorted(reference.glob("*.csv")):
            if path.name == "runtime.csv":
                continue
            pd.testing.assert_frame_equal(
                pd.read_csv(path),
                pd.read_csv(RESULTS / path.name),
                check_dtype=False,
                check_exact=False,
                rtol=1e-8,
                atol=1e-10,
            )
        print("Full analysis matched the published tables. Runtime is machine dependent.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--full", action="store_true", help="Regenerate the complete benchmark and analysis"
    )
    with TemporaryDirectory(prefix="chronoplc-check-") as tmp:
        os.environ["CHRONO_RUNS"] = str(Path(tmp) / "runs")
        os.environ["CHRONO_RESULTS"] = str(Path(tmp) / "results")
        reproduce(parser.parse_args().full)
