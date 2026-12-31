import itertools

import pytest
from fastapi.testclient import TestClient

from chronoplc.api import app
from chronoplc.lab import Session, simulate

client = TestClient(app, base_url="http://localhost")


def session(*kinds):
    return simulate(Session(faults=[{"scan": 1, "kind": kind} for kind in kinds]))


def test_recording():
    data = session()
    assert not data["events"] and data["actual"] == data["baseline"]
    rows = data["frames"]
    assert len(rows) == 1187
    assert sum(b["present"] > a["present"] for a, b in itertools.pairwise(rows)) == 12


@pytest.mark.parametrize(
    "fault,layer",
    [
        ("logic", "Logic"),
        ("coil", "Execution"),
        ("deadline", "Runtime"),
        ("heartbeat", "Runtime"),
        ("bin", "Process"),
    ],
)
def test_overlay(fault, layer):
    d = session(fault)
    assert layer in d["frames"][0]["layers"]
    assert not d["frames"][52]["layers"]
    assert d["actual"] == d["baseline"]
    assert session()["events"] == []


def test_link():
    assert any(e["layer"] == "Correlation" for e in session("logic", "heartbeat")["events"])
    s = Session(faults=[{"scan": 1, "kind": "deadline"}, {"scan": 100, "kind": "logic"}])
    assert not any(e["layer"] == "Correlation" for e in simulate(s)["events"])


def test_validation():
    for fault in [
        {"scan": 0, "kind": "bin"},
        {"scan": 1188, "kind": "logic"},
        {"scan": 1, "kind": "invalid"},
    ]:
        assert client.post("/api/lab", json={"faults": [fault]}).status_code == 422
    assert (
        client.post("/api/lab", json={}, headers={"origin": "https://example.org"}).status_code
        == 403
    )
    assert client.post("/api/lab", json={"x": "a" * 9000}).status_code == 413


def test_legal_coils_illegal_transition():
    data = simulate(Session(faults=[{"scan": 40, "kind": "route"}]))
    assert data["frames"][39]["layers"] == ["Execution"]
    assert "before parcel cleared" in data["events"][0]["reason"]
