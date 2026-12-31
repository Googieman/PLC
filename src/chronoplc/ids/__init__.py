"""A causal integrity monitor. The input contract has no label or true position."""

from collections import deque

import numpy as np

from .. import CFG, MS, PERIOD, SEC, SEED
from ..timing import choose_block, trace
from ..twin import simulate


class Motion:
    def __init__(self):
        self.last = None
        self.window = deque()
        self.sums = [0.0, 0.0]
        self.first = 0

    def read(self, t, i, x):
        prev = self.last
        self.last = t, i, x
        if prev is None or prev[1] != i:
            self.window.clear()
            self.sums = [0.0, 0.0]
            self.first = t
            return None
        elapsed = t - prev[0]
        if elapsed <= 0:
            raise ValueError("Position times must increase")
        diff = x - prev[2]
        errors = [abs(diff - CFG["speed_mm_s"] * dt / SEC) for dt in (PERIOD, elapsed)]
        self.window.append((t, errors))
        for j in (0, 1):
            self.sums[j] += errors[j]
        cutoff = t - CFG["window_ms"] * MS
        while self.window[0][0] <= cutoff:
            _, old = self.window.popleft()
            for j in (0, 1):
                self.sums[j] -= old[j]
        avg = [s / len(self.window) for s in self.sums] if cutoff >= self.first else [0.0, 0.0]
        return (*errors, *avg)


class Monitor:
    def __init__(self, thresholds):
        self.thresholds = thresholds
        self.motion = Motion()
        self.pending = {}
        self.events = []
        self.triggered = set()
        self.t = -1
        self.observation_seq = 0

    def emit(self, t, i, detector, kind, reason, value=None, limit=None):
        self.events.append(
            {
                "t": int(t),
                "parcel": int(i),
                "detector": detector,
                "kind": kind,
                "reason": reason,
                "value": value,
                "limit": limit,
                "observation_seq": self.pending[i][3]
                if kind == "warning"
                else self.observation_seq,
            }
        )

    def advance(self, t, inclusive=True):
        if t < self.t:
            raise ValueError("Out-of-order observation")
        self.t = t
        for i, entry in self.pending.items():
            deadline = entry[1]
            if not entry[2] and (t > deadline or (inclusive and t == deadline)):
                self.emit(deadline, i, "all", "warning", "Bin confirmation overdue")
                entry[2] = True

    def feed(self, row):
        t, i, op, x, b = row
        self.advance(t, False)
        self.observation_seq += 1
        if op == "position":
            f = self.motion.read(t, i, x)
            if f:
                for d, c in self.thresholds.items():
                    j = int(d in ("D2", "D4"))
                    if (i, d) in self.triggered:
                        continue
                    rule = f[j] > c["rule"]
                    rolling = c.get("score") is not None and f[j + 2] > c["score"]
                    if rule and rolling:
                        self.emit(
                            t,
                            i,
                            d,
                            "motion",
                            "Instant and sustained movement deviation",
                            f[j],
                            c["rule"],
                        )
                        self.events[-1].update(rolling_mm=f[j + 2], rolling_limit_mm=c["score"])
                    elif rule:
                        self.emit(t, i, d, "motion", "Movement outside tolerance", f[j], c["rule"])
                    elif rolling:
                        self.emit(
                            t, i, d, "motion", "Sustained movement deviation", f[j + 2], c["score"]
                        )
                    else:
                        continue
                    self.triggered.add((i, d))
        elif op == "sort":
            self.pending[i] = [b, t + CFG["confirmation_ms"] * MS, False, self.observation_seq]
        elif op == "bin":
            entry = self.pending.pop(i, None)
            if entry is None:
                raise ValueError("No matching parcel")
            if b != entry[0]:
                self.emit(t, i, "all", "destination", f"Reported {entry[0]}, observed {b}")
            elif entry[2]:
                self.emit(t, i, "all", "resolved", f"Late confirmation · Bin {b}")
            else:
                self.emit(t, i, "all", "verified", f"Bin {b} confirmed")
        else:
            raise ValueError("Unknown observation")

    def run(self, observations, end):
        for row in observations:
            self.feed(row)
        self.advance(end)
        return self.events


def calibrate():
    """Use maximum movement discrepancy per normal parcel for the alarm budget."""
    peaks = []
    for j in range(CFG["traces_per_split"]):
        m = Motion()
        mx = np.zeros((CFG["duration_s"], 4))
        for t, i, op, x, _ in simulate(
            trace("cal", j), "normal", SEED + 4000 + j, CFG["duration_s"]
        ):
            if op == "position":
                f = m.read(t, i, x)
                if f:
                    mx[i - 1] = np.maximum(mx[i - 1], f)
        peaks.extend(mx)
    p = np.asarray(peaks)
    thresholds = {}
    for d in CFG["detectors"]:
        j = int(d in ("D2", "D4"))
        cols = [j, j + 2] if d in ("D3", "D4") else [j]
        dist = p[:, cols]
        scale = np.maximum(np.quantile(dist, 0.97, axis=0), 1e-9)
        combined = (dist / scale).max(axis=1)
        factor = np.quantile(combined, 1 - CFG["calibration_false_fraction"], method="higher")
        cut = scale * factor
        thresholds[d] = {
            "rule": float(cut[0]),
            "score": float(cut[1]) if len(cols) > 1 else None,
            "calibration_alarms": int(np.any(dist > cut, axis=1).sum()),
            "parcels": len(p),
        }
    return {
        "thresholds": thresholds,
        "block": choose_block([trace("fit", j) for j in range(CFG["traces_per_split"])]),
    }


def score(events, truth, duration, d, matches=None):
    decisions = [e for e in events if e["detector"] in ("all", d)]
    alerts = [e for e in decisions if e["kind"] in ("motion", "destination")]
    incidents = {(a["parcel"], a["type"]): a for a in truth}
    bad = {a["parcel"] for a in truth}
    matched = set()
    delays = []
    false = set()
    for e in alerts:
        key = e["parcel"], e["kind"]
        a = incidents.get(key)
        if a and a["start"] <= e["t"] <= a["end"] and key not in matched:
            matched.add(key)
            delays.append((e["t"] - a["start"]) / MS)
            if matches is not None:
                matches.append(
                    {
                        "parcel": e["parcel"],
                        "onset_ns": a["start"],
                        "alert_ns": e["t"],
                        "delay_ms": delays[-1],
                        "check": e["reason"],
                    }
                )
        elif e["parcel"] not in bad:
            false.add(e["parcel"])
    n, hit, clean = len(truth), len(matched), duration - len(bad)

    def ratio(x, y):
        return x / y if y else None

    warned = {e["parcel"] for e in decisions if e["kind"] == "warning"}
    answered = {e["parcel"] for e in decisions if e["kind"] in ("resolved", "destination")}
    return {
        "false": len(false),
        "clean": clean,
        "fa1000": ratio(1000 * len(false), clean),
        "detected": hit,
        "incidents": n,
        "missed": n - hit,
        "alerts": len(alerts),
        "unmatched": len(alerts) - hit,
        "motion": sum(e["kind"] == "motion" for e in alerts),
        "destination": sum(e["kind"] == "destination" for e in alerts),
        "warnings": len(warned),
        "open_warnings": len(warned - answered),
        "recall": ratio(hit, n),
        "precision": ratio(hit, len(alerts)),
        "f1": ratio(2 * hit, n + len(alerts)),
        "delay_ms": float(np.median(delays)) if delays else None,
    }
