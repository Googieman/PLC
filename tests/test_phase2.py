"""Unit tests for ChronoPLC Phase 2 multi-PLC harness, gate, and API."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from phase2 import MS, SEC
from phase2.gate import evaluate_gate
from phase2.ids_v2 import AdaptiveMonitor
from phase2.plant import SharedConveyor, expected_outputs, truth_labels
from phase2.schema import ScanSample, validate_stream


def test_schema_validation():
    samples = [
        ScanSample(
            runtime="beremiz_bare",
            mode="bare",
            protocol="modbus_tcp",
            seq=1,
            t_ns=10_000_000,
            dt_ns=10_000_000,
            rtt_ns=500_000,
            heartbeat=1,
            inputs={"enable": True, "route_bit": False, "present": True},
            outputs={"motor": True, "gate_a": True, "gate_b": False},
            position_mm=10.0,
        ),
        ScanSample(
            runtime="beremiz_bare",
            mode="bare",
            protocol="modbus_tcp",
            seq=2,
            t_ns=20_000_000,
            dt_ns=10_000_000,
            rtt_ns=480_000,
            heartbeat=2,
            inputs={"enable": True, "route_bit": False, "present": True},
            outputs={"motor": True, "gate_a": True, "gate_b": False},
            position_mm=20.0,
        ),
    ]
    validate_stream(samples)


def test_expected_outputs_truth_table():
    assert expected_outputs(False, False, True) == {"motor": False, "gate_a": False, "gate_b": False}
    assert expected_outputs(True, False, True) == {"motor": True, "gate_a": True, "gate_b": False}
    assert expected_outputs(True, True, True) == {"motor": True, "gate_a": False, "gate_b": True}
    assert expected_outputs(True, True, False) == {"motor": True, "gate_a": False, "gate_b": False}


def test_plant_produces_no_labels_in_observations():
    plant = SharedConveyor("drift", seed=42, duration_s=5)
    obs = []
    for _ in range(500):
        batch, _ = plant.step(10 * MS)
        obs.extend(batch)
        if plant.done:
            break
    assert obs
    assert all(len(row) == 5 for row in obs)
    truth = truth_labels("drift", 5)
    assert truth and truth[0]["type"] == "motion"


def test_gate_pass_and_fail_logic():
    timing = [{"runtime": "a", "p99_ms": 10.2}, {"runtime": "b", "p99_ms": 11.4}]
    same_pass = [
        {"runtime": "a", "label": "A", "holdout": False, "detector": "D4", "fa1000": 15.0, "recall": 0.85, "f1": 0.86},
        {"runtime": "b", "label": "B", "holdout": True, "detector": "D4", "fa1000": 20.0, "recall": 0.82, "f1": 0.84},
    ]
    transfer_pass = [
        {"cal_runtime": "a", "test_runtime": "b", "detector": "D4", "fa1000": 22.0, "recall": 0.82, "f1": 0.83},
        {"cal_runtime": "b", "test_runtime": "a", "detector": "D4", "fa1000": 18.0, "recall": 0.84, "f1": 0.85},
    ]
    noise_pass = [
        {"runtime": "a", "detector": "D4", "fa1000": 45.0},
        {"runtime": "b", "detector": "D4", "fa1000": 60.0},
    ]
    assert evaluate_gate(timing, same_pass, transfer_pass, noise_pass)["verdict"] == "PASS"

    noise_fail = [
        {"runtime": "a", "detector": "D4", "fa1000": 450.0},
        {"runtime": "b", "detector": "D4", "fa1000": 60.0},
    ]
    res = evaluate_gate(timing, same_pass, transfer_pass, noise_fail)
    assert res["verdict"] == "FAIL"
    assert "a" in res["failing_runtimes"]


def test_adaptive_monitor_handles_noise_shift():
    plant = SharedConveyor("noise_shift", seed=101, duration_s=12)
    obs = []
    for _ in range(1300):
        batch, _ = plant.step(10 * MS)
        obs.extend(batch)
        if plant.done:
            break
    events = AdaptiveMonitor().run(obs, 12 * SEC)
    motion_fa = {e["parcel"] for e in events if e["kind"] == "motion"}
    assert len(motion_fa) <= 2  # robust to +50% sensor noise shift
