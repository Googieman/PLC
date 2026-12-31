"""Offline integrity checks over captured ClassicLadder I/O. No HAL commands."""

import csv
import hashlib
import io
from typing import Literal

from pydantic import BaseModel, Field

from . import ROOT

GOLD = "e6dc6b1be9148c238ed0da672dd2a912c80c56d4d17a37084d17d87c36e098cc"


class Fault(BaseModel, extra="forbid", strict=True):
    scan: int = Field(ge=1)
    kind: Literal["logic", "coil", "route", "deadline", "heartbeat", "bin"]


class Session(BaseModel, extra="forbid"):
    faults: list[Fault] = Field(default_factory=list, max_length=50)


def digest(program):
    return hashlib.sha256(program).hexdigest()


def inspect_scan(row, prev, program_hash):
    hits = {}
    if program_hash != GOLD:
        hits["Logic"] = "Ladder file differs from approved SHA-256"
    a, b = row["coil_a"], row["coil_b"]
    expected = (row["present"] * (1 - row["select_b"]), row["present"] * row["select_b"])
    if (a, b) != expected:
        hits["Execution"] = f"Expected A/B {expected[0]}/{expected[1]}, observed {a}/{b}"
    if prev and prev["present"] and row["present"] and row["select_b"] != prev["select_b"]:
        hits["Execution"] = "Route changed before parcel cleared"
    issues = []
    if row["dt_ns"] > 12_000_000:
        issues.append("Scan exceeded 12 ms")
    if row["dt_ns"] > 25_000_000:
        issues.append("25 ms watchdog expired")
    if row["heartbeat"] != (prev["heartbeat"] + 1 if prev else 2):
        issues.append("Heartbeat discontinuity")
    if issues:
        hits["Runtime"] = " · ".join(issues)
    if row["bin"] != row["expected_bin"]:
        hits["Process"] = "Virtual bin disagrees with route selection"
    return hits


def correlate(layers):
    if {"Logic", "Execution"} <= layers:
        return "Logic change and output divergence"
    if "Runtime" in layers and "Execution" in layers:
        return "Runtime and execution disagreement"
    if "Execution" in layers and "Process" in layers:
        return "Output and destination disagreement"
    return "Multiple integrity signals"


def simulate(session):
    program = (ROOT / "plc/sorter.clp").read_bytes()
    original = digest(program)
    # Compare a synthetic in-memory program snapshot. Never load it into HAL.
    altered = digest(program.replace(b"2-0-50/1", b"1-0-50/1", 1) + b"\n")
    raw = (ROOT / "recordings/sorter.csv").read_bytes()
    if digest(raw) != "8cd51ad65ab9e3e84ac2771316c4543d46a33654284e6c0f91d02cca705086e9":
        raise ValueError("Unverified sorter recording")
    with io.StringIO(raw.decode()) as f:
        source = [{k: int(v) for k, v in r.items()} for r in csv.DictReader(f)]
    if any(x.scan > len(source) for x in session.faults):
        raise ValueError("Scan outside recording")
    if any(
        x.kind == "route"
        and (x.scan < 2 or not source[x.scan - 1]["present"] or not source[x.scan - 2]["present"])
        for x in session.faults
    ):
        raise ValueError("Route change needs an occupied sorter")
    frames = []
    events = []
    recent = {}
    previous = {}
    last_cluster = ()
    elapsed = 0
    for row in source:
        i = row["seq"]
        active = {
            x.kind
            for x in session.faults
            if 0 <= i - x.scan < (1 if x.kind in ("deadline", "route") else 50)
        }
        code = altered if "logic" in active else original
        if (
            "route" in active
            and row["present"]
            and frames
            and frames[-1]["present"]
            and any(x.scan == i and x.kind == "route" for x in session.faults)
        ):
            row["select_b"] ^= 1
            row["coil_a"], row["coil_b"] = row["coil_b"], row["coil_a"]
        if "coil" in active:
            row["coil_a"] ^= 1
        if any(x.scan == i and x.kind == "deadline" for x in session.faults):
            row["dt_ns"] = 32_000_000
        if "heartbeat" in active:
            row["heartbeat"] = frames[-1]["heartbeat"] if frames else 1
        row["expected_bin"] = ("B" if row["select_b"] else "A") if row["present"] else "—"
        row["bin"] = {(0, 0): "—", (1, 0): "A", (0, 1): "B", (1, 1): "Both"}[
            row["coil_a"], row["coil_b"]
        ]
        if "bin" in active:
            row["bin"] = "B" if row["bin"] == "A" else "A"
        elapsed += row["dt_ns"]
        hits = inspect_scan(row, frames[-1] if frames else None, code)

        def emit(layer, reason, i=i, elapsed=elapsed):
            events.append({"scan": i, "layer": layer, "reason": reason, "ms": elapsed / 1e6})

        for layer, reason in hits.items():
            recent[layer] = elapsed
            if previous.get(layer) != reason:
                emit(layer, reason)
        previous = hits
        layers = tuple(sorted(k for k, v in recent.items() if elapsed - v <= 250_000_000))
        cluster = layers if len(layers) > 1 else ()
        if cluster and cluster != last_cluster:
            emit("Correlation", correlate(set(cluster)) + " · " + " + ".join(cluster))
        last_cluster = cluster
        frames.append(
            {
                **row,
                "ms": elapsed / 1e6,
                "layers": list(hits),
                "cluster": list(cluster),
                "hash": code,
                "active": sorted(active),
            }
        )
    return {
        "frames": frames,
        "events": events,
        "baseline": GOLD,
        "actual": original,
        "faults": session.faults,
    }
