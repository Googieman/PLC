import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from chronoplc import CFG, MS, PERIOD, RAW, SEC, api, runner, timing
from chronoplc import storage as st
from chronoplc.analysis import interval
from chronoplc.ids import Monitor, Motion, score
from chronoplc.twin import Conveyor, labels, simulate
from plc.capture import validate

T = {d: {"rule": 0.5, "score": 0.2 if d in ("D3", "D4") else None} for d in CFG["detectors"]}
study = {"thresholds": T, "block": 4, "config": CFG, "inputs": {}}


@pytest.fixture
def local(tmp_path, monkeypatch):
    for mod in (st, runner, api):
        monkeypatch.setattr(mod, "RUNS", tmp_path)
    st.init()
    st.write(tmp_path / "study.json", study)
    return TestClient(api.app, base_url="http://localhost")


def test_measured_pilot():
    assert len(timing.validate(RAW / "pilot/accepted.csv", 500)) == 500
    with pytest.raises(ValueError):
        timing.validate(RAW / "pilot/synthetic_gap.csv")
    with pytest.raises(ValueError):
        validate(4, PERIOD, 5, (2, 3))
    with pytest.raises(ValueError):
        validate(3, -1, 4, (2, 3))


def test_timing_sources_exclude_reference(monkeypatch):
    seen = []

    def fake(group, i):
        seen.append(group)
        return np.arange(CFG["updates_per_trace"]) + PERIOD

    monkeypatch.setattr(timing, "trace", fake)
    for m in CFG["models"][:-1] + ["shuffled"]:
        v = timing.generate(m, 0, 4)
        assert len(v) == 6000 and (v == timing.generate(m, 0, 4)).all()
    assert set(seen) == {"fit"}
    timing.generate("reference", 0, 4)
    assert seen[-1] == "test"


def test_lag_undefined_when_constant():
    assert timing.lag(np.full(100, 10)) is None


def test_motion_14_ms():
    c = Conveyor("normal", 0, 1, noise=0.0)
    assert c.step(14 * MS)[0][3] == 14.0
    m = Motion()
    m.read(0, 1, 0)
    assert m.read(14 * MS, 1, 14)[:2] == (4, 0)


def test_alert_variants_and_parcel_reset():
    d = Monitor(T)
    e = d.run(
        [(0, 1, "position", 0, ""), (14 * MS, 1, "position", 14, ""), (SEC, 2, "position", 0, "")],
        SEC,
    )
    assert [a["detector"] for a in e] == ["D1", "D3"]
    assert d.motion.first == SEC


def test_statistics_additional_detection():
    rows = [(i * PERIOD, 1, "position", i * 10.3, "") for i in range(16)]
    decisions = Monitor(T).run(rows, SEC)
    assert {a["detector"] for a in decisions} == {"D3", "D4"}
    assert all(a["t"] == 100 * MS for a in decisions)


@pytest.mark.parametrize(
    "arrival,destination,expected",
    [
        (79, "A", ["verified"]),
        (80, "A", ["verified"]),
        (81, "A", ["warning", "resolved"]),
        (90, "B", ["warning", "destination"]),
        (20, "B", ["destination"]),
        (None, None, ["warning"]),
    ],
)
def test_deadline(arrival, destination, expected):
    rows = [(0, 42, "sort", 0, "A")]
    if arrival:
        rows.append((arrival * MS, 42, "bin", 0, destination))
    events = Monitor(T).run(rows, SEC)
    assert [e["kind"] for e in events] == expected
    assert all(e["t"] == 80 * MS for e in events if e["kind"] == "warning")
    if arrival is None:
        assert score(events, [], 1, "D4")["open_warnings"] == 1


def test_out_of_order():
    with pytest.raises(ValueError):
        Monitor(T).run([(2, 2, "position", 1, ""), (1, 2, "position", 2, "")], SEC)


def test_clean_no_noise():
    readings = list(simulate([PERIOD] * 100, "normal", 0, 1, noise=0))
    assert [r[2] for r in readings][-2:] == ["sort", "bin"]
    assert [e["kind"] for e in Monitor(T).run(readings, SEC)] == ["verified"]


def test_scoring_outside_monitor():
    rows = list(simulate([PERIOD] * 100, "conflict", 1, 1))
    e = Monitor(T).run(rows, SEC)
    assert score(e, labels("conflict", 1), 1, "D4")["detected"] == 1
    assert score(e, [], 1, "D4")["false"] == 1
    assert e == Monitor(T).run(rows, SEC)


def test_replay_on_different_batch_boundaries():
    rows = list(simulate([PERIOD] * 800, "showcase", 3, 8))
    expected = Monitor(T).run(rows, 8 * SEC)
    m = Monitor(T)
    for start in range(0, len(rows), 17):
        for row in rows[start : start + 17]:
            m.feed(row)
    m.advance(8 * SEC)
    assert expected == m.events
    assert score(expected, labels("showcase", 8), 8, "D4")["open_warnings"] == 1


def test_bootstrap_pairs():
    assert interval([2, 2, 2]) == [2, 2, 2]


def test_recovery_and_api(local):
    request = {
        "mode": "study",
        "models": ["fixed"],
        "scenarios": ["normal", "conflict"],
        "duration": 10,
    }
    b = local.post("/api/batches", json=request).json()
    r = st.claim()
    summary = runner.run(r, study)
    st.finish(r["id"], "complete", summary)
    first = (st.folder(r) / "events.json").read_bytes()
    interrupted = st.claim()
    st.recover()
    assert st.get(interrupted["id"])["status"] == "interrupted"
    assert local.post("/api/retry/" + b["batch"], json={}).json()["queued"] == 1
    runner.work(True)
    done = st.get(interrupted["id"])
    assert done["attempt"] == 2 and done["status"] == "complete"
    assert first == (st.folder(r) / "events.json").read_bytes()
    assert runner.replay(done) == local.get("/api/runs/" + done["id"]).json()["events"]
    assert len(local.get("/api/results").json()) == 8
    assert len(local.get("/api/summary.csv").text.splitlines()) == 9
    assert (
        local.post(
            "/api/batches", json=request, headers={"origin": "https://example.org"}
        ).status_code
        == 403
    )


def test_live_vs_replay_with_synthetic_source(local):
    b = st.enqueue(runner.plan("live", [], ["showcase"], 1, 10))
    r = st.claim()
    stream = ((i, PERIOD, i + 1) for i in range(1, 1001))
    result = runner.run(r, study, stream)
    updates = [
        json.loads(line) for line in (st.folder(r) / "stream.jsonl").read_text().splitlines()
    ]
    assert runner.replay(r) == [e for u in updates for e in u["events"]]
    assert updates[-1]["seq"] == 1000
    assert result["steps"] == 1000
    st.finish(r["id"], "complete", result)
    assert b["ids"] == [r["id"]]


def test_invalid_live_sample(local):
    st.enqueue(runner.plan("live", [], ["normal"], 1, 10))
    with pytest.raises(ValueError):
        runner.run(st.claim(), study, [(2, PERIOD, 3)])


def test_job_validation(local):
    for req in [
        {"mode": "live", "duration": 120},
        {"mode": "bad"},
        {"mode": "study", "repeats": 20},
        {"mode": "study", "models": ["unknown"]},
    ]:
        assert local.post("/api/batches", json=req).status_code == 422
    assert local.get("/api/runs/unknown").status_code == 404


def test_consecutive_late_clusters():
    a = timing.describe(np.array([11, 11, 10, 11, 11, 11]) * MS)
    assert a["longest_late_run"] == 3 and a["late_bursts"] == 2
    assert timing.describe(np.array([PERIOD] * 10))["late_bursts"] == 0


def test_simultaneous_rule_and_score():
    rows = [(i * PERIOD, 1, "position", i * 10.18, "") for i in range(10)]
    rows.append((10 * PERIOD, 1, "position", 103.0, ""))
    e = Monitor(T).run(rows, SEC)
    both = next(x for x in e if x["detector"] == "D4")
    assert both["rolling_mm"] > both["rolling_limit_mm"] and both["value"] > both["limit"]


def test_corrupt_labels_detected(local):
    st.enqueue(runner.plan("study", ["fixed"], ["conflict"], 1, 10))
    r = st.claim()
    runner.run(r, study)
    runner.replay(r)
    st.write(st.folder(r) / "labels.json", [])
    with pytest.raises(ValueError, match="Scoring labels"):
        runner.replay(r)


def test_changed_inputs_rejected():
    with pytest.raises(ValueError, match="Recording changed"):
        runner.validate_study({**study, "inputs": {"pilot/accepted.csv": "changed"}})


def test_live_stream_is_independent_of_readers(local):
    st.enqueue(runner.plan("live", [], ["showcase"], 1, 10))
    r = st.claim()

    def samples():
        for i in range(1, 1101):
            yield i, PERIOD, i + 1
            if i == 1:
                _, updates = api.read_updates(r["id"], 0)
                assert updates[0]["seq"] == 1
                assert not api.read_updates(r["id"], 1)[1]

    data = runner.run(r, study, samples())
    st.finish(r["id"], "complete", data)
    assert data["steps"] == 1000 and runner.replay(st.get(r["id"]))
    assert api.read_updates(r["id"], 0)[1] == []


def test_partial_live_excluded(local):
    st.enqueue(runner.plan("live", [], ["showcase"], 1, 10))
    r = st.claim()
    with pytest.raises(ValueError, match="discontinuity"):
        runner.run(r, study, [(1, PERIOD, 2), (3, PERIOD, 4)])
    assert not st.folder(r).exists()
    assert local.get("/api/results").json() == []
