"""One engine for measured timing, scenario comparisons and causal replay."""

import fcntl
import hashlib
import json
import os
import time
import traceback
from contextlib import contextmanager

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from plc import capture

from .. import CFG, RAW, RUNS, SEC, SEED
from .. import storage as store
from ..ids import Monitor, calibrate, score
from ..timing import describe, generate
from ..twin import Conveyor, labels, simulate

COLS = ["t", "parcel", "op", "value", "bin"]


def setup_study():
    files = [
        RAW / f"{split}-{j:02d}.csv"
        for split in ("fit", "cal", "test")
        for j in range(CFG["traces_per_split"])
    ]
    return dict(
        config=CFG,
        inputs={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
        **calibrate(),
    )


def validate_study(study):
    if study["config"] != CFG:
        raise ValueError("Protocol changed. Recalibrate in a new run directory.")
    for name, digest in study["inputs"].items():
        if hashlib.sha256((RAW / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Recording changed: {name}")


def plan(mode, models, scenarios, reps, duration=None, noise=1.0):
    if mode == "live":
        return [("live", "live", scenarios[0], 0, SEED + 3000, duration or 30, noise)]
    return [
        (mode, m, s, j, SEED + 3000 + j, duration or CFG["duration_s"], noise)
        for j in range(reps)
        for s in scenarios
        for m in models
    ]


def observations(path):
    tab = pq.read_table(path / "observations.parquet")
    if not np.array_equal(tab["seq"].to_numpy(), np.arange(1, tab.num_rows + 1)):
        raise ValueError("Observation sequence gap")
    return list(zip(*(tab[c].to_pylist() for c in COLS)))


def save_table(path, rows, names, run_id):
    tab = pa.table(dict(zip(names, zip(*rows))))
    tab = tab.append_column("seq", pa.array(np.arange(1, len(rows) + 1)))
    tab = tab.replace_schema_metadata(
        {"run_id": run_id, "t": "ns", "position": "mm", "source": "SimPy"}
    )
    pq.write_table(tab, path, compression="zstd")


def replay(r):
    path = store.folder(r)
    return audit(path, r)


def audit(path, r):
    """Check stored timers, regenerate the plant and replay decisions without labels."""
    m = store.load(path / "manifest.json")
    if m["config"] != CFG:
        raise ValueError("Use the original protocol for replay")
    for key in ("id", "attempt", "model", "scenario", "seed", "duration", "noise", "rep"):
        if m["run"][key] != r[key]:
            raise ValueError(f"Run manifest mismatch for {key}")
    tt = pq.read_table(path / "timing.parquet")
    ds = tt["dt_ns"].to_numpy()
    if not np.array_equal(tt["seq"].to_numpy(), np.arange(1, len(ds) + 1)) or np.any(ds <= 0):
        raise ValueError("Timing discontinuity during replay")
    if r["model"] != "live":
        source = generate(r["model"], r["rep"], SEED + 8000 + r["rep"], m["block"])
        if not np.array_equal(ds, source[: len(ds)]):
            raise ValueError("Intervals do not match source")
    if not ds[:-1].sum() < r["duration"] * SEC <= ds.sum():
        raise ValueError("Wrong timing horizon")
    obs = observations(path)
    if obs != list(simulate(ds, r["scenario"], r["seed"], r["duration"], r["noise"])):
        raise ValueError("Plant observations diverged")
    decisions = Monitor(m["thresholds"]).run(obs, r["duration"] * SEC)
    if decisions != store.load(path / "events.json"):
        raise ValueError("Replay diverged")
    truth = labels(r["scenario"], r["duration"])
    if truth != store.load(path / "labels.json"):
        raise ValueError("Scoring labels diverged")
    data = store.load(path / "summary.json")
    if r.get("summary") and json.loads(r["summary"]) != data:
        raise ValueError("Summary mismatch")
    if data["steps"] != len(ds) or data["scores"] != {
        d: score(decisions, truth, r["duration"], d) for d in CFG["detectors"]
    }:
        raise ValueError("Scoring diverged")
    return decisions


def view(t, deltas, events, rows, partial=False):
    return {
        "elapsed": t / SEC,
        "intervals": [int(d) for d in deltas],
        "events": events,
        "observations": rows,
        "partial": partial,
    }


def run(r, study, stream=None):
    start = time.monotonic()
    parent = store.folder(r)
    path = parent.with_name(parent.name + ".partial")
    path.mkdir(parents=True, exist_ok=False)
    duration, model, rep = r["duration"], r["model"], r["rep"]
    live = model == "live"
    if live and stream is None:
        with capture.setup():
            return run_live(r, study, path, parent, start, capture.samples((duration + 1) * 100))
    if not live:
        interval = generate(model, rep, SEED + 8000 + rep, study["block"])
        stream = ((i, int(v), i + 1) for i, v in enumerate(interval, 1))
    return run_live(r, study, path, parent, start, stream)


def run_live(r, study, path, parent, start, stream):
    duration, scenario, model = r["duration"], r["scenario"], r["model"]
    live = model == "live"
    sim = Conveyor(scenario, r["seed"], duration, r["noise"])
    mon = Monitor(study["thresholds"])
    rows = []
    intervals = []
    truth = labels(scenario, duration)
    manifest = {
        **study,
        "run": r,
        "timing_seed": SEED + 8000 + r["rep"] if model in ("independent", "correlated") else None,
        "timing_split": {"reference": "test", "fixed": None, "live": None}.get(model, "fit"),
        "detector_version": "1.0.0",
        "source": "live ClassicLadder thread" if live else model,
        "trace_id": f"{r['id']}-{r['attempt']}",
    }
    store.write(path / "manifest.json", manifest)
    last_sent = 0
    with (path / "stream.jsonl").open("w") as out:
        begin = e0 = d0 = 0
        for seq, dt, count in stream:
            if sim.done:
                if live:
                    continue  # exhaust finite sample generator to check for overruns
                break
            if seq != len(intervals) + 1 or count != seq + 1 or dt <= 0 or (live and dt >= SEC):
                raise ValueError("Timing discontinuity")
            intervals.append(dt)
            for row in sim.step(dt):
                mon.feed(row)
                rows.append(row)
            mon.advance(sim.env.now)
            if live and (time.monotonic() - last_sent > 0.1 or sim.done):
                if time.monotonic() - start - sim.env.now / SEC > 2:
                    raise ValueError("Capture stalled")
                update = view(sim.env.now, intervals[d0:], mon.events[e0:], rows[begin:], True)
                update.update(offset=d0, seq=len(intervals))
                print(json.dumps(update), file=out, flush=True)
                begin, e0, d0 = len(rows), len(mon.events), len(intervals)
                last_sent = time.monotonic()
    if not sim.done:
        raise ValueError("Trace ended early")
    scores = {d: score(mon.events, truth, duration, d) for d in CFG["detectors"]}
    ds = np.array(intervals, dtype=np.int64)
    summary = {
        "timing": describe(ds),
        "scores": scores,
        "steps": len(ds),
        "runtime_s": time.monotonic() - start,
    }
    store.write(path / "events.json", mon.events)
    store.write(path / "labels.json", truth)
    store.write(path / "summary.json", summary)
    save_table(path / "observations.parquet", rows, COLS, r["id"])
    pq.write_table(
        pa.table({"seq": np.arange(1, len(ds) + 1), "dt_ns": ds}),
        path / "timing.parquet",
        compression="zstd",
    )
    if pq.read_metadata(path / "observations.parquet").num_rows != len(rows):
        raise ValueError("Observation count mismatch")
    os.replace(path, parent)
    return summary


@contextmanager
def exclusive():
    store.init()
    with (RUNS / "worker.lock").open("a") as fd:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        store.recover()
        yield


def work(once=False):
    with exclusive():
        study = store.load(RUNS / "study.json")
        validate_study(study)
        while True:
            r = store.claim()
            if not r:
                if once:
                    return
                time.sleep(0.25)
                continue
            try:
                summary = run(r, study)
                replay(r)
                store.finish(r["id"], "complete", summary)
            except (KeyboardInterrupt, SystemExit):
                store.finish(r["id"], "interrupted", note="Worker stopped before commit")
                raise
            except Exception as e:  # noqa: BLE001 - isolate an invalid job from the queue
                traceback.print_exc()
                store.finish(r["id"], "invalid", note=str(e)[:500])
