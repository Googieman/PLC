"""Shared conveyor plant & fault injector for Phase 2 multi-PLC evaluation.

Ground-truth labels are generated strictly separately from the observation stream
so detectors never see labels or true positions.
"""

from __future__ import annotations

import numpy as np
import simpy

from . import MS, SEC

SPEED_MM_S = 1000.0
BASE_SIGMA_MM = 0.08


def target_bin(parcel_id: int) -> str:
    return "ABBA"[(parcel_id - 1) % 4]


def parcel_fault_kind(parcel_id: int, scenario: str) -> str:
    if scenario == "showcase":
        return ["delay", "conflict", "normal", "drift", "stale", "noise_shift", "net_jitter", "normal"][
            parcel_id % 8
        ]
    if scenario in ("normal", "noise_shift", "net_jitter"):
        return "normal"
    if parcel_id % 4 != 1:
        return "normal"
    return scenario


def truth_labels(scenario: str, duration_s: int) -> list[dict]:
    """Return ground-truth incident windows for scoring (never fed to IDS)."""
    records = []
    for i in range(1, duration_s + 1):
        k = parcel_fault_kind(i, scenario)
        if k not in ("drift", "stale", "conflict"):
            continue
        t0 = (i - 1) * SEC
        is_motion = k in ("drift", "stale")
        records.append(
            {
                "parcel": i,
                "type": "motion" if is_motion else "destination",
                "kind": k,
                "start": t0 + (300 if is_motion else 800) * MS,
                "end": t0 + (560 if is_motion else 990) * MS,
            }
        )
    return records


def expected_outputs(enable: bool, route_bit: bool, present: bool) -> dict[str, bool]:
    if not enable:
        return {"motor": False, "gate_a": False, "gate_b": False}
    if present:
        return {"motor": True, "gate_a": not route_bit, "gate_b": route_bit}
    return {"motor": True, "gate_a": False, "gate_b": False}


class SharedConveyor:
    """Deterministic SimPy conveyor plant driven by real or replayed PLC intervals."""

    def __init__(self, scenario: str, seed: int, duration_s: int, noise_mult: float = 1.0):
        self.scenario = scenario
        self.duration_s = duration_s
        self.end = duration_s * SEC
        self.noise_mult = 1.5 if scenario == "noise_shift" else noise_mult
        self.env = simpy.Environment()
        self.buffer: list[tuple[int, int, str, float, str]] = []
        self.noise = np.random.default_rng(seed).normal(
            0.0, BASE_SIGMA_MM * self.noise_mult, size=duration_s * 1000 + 200
        )
        self.live_fault: str | None = None
        self.env.process(self._arrivals(duration_s))

    def _effective_kind(self, parcel_id: int) -> str:
        if self.live_fault is not None:
            return self.live_fault
        return parcel_fault_kind(parcel_id, self.scenario)

    def _arrivals(self, duration_s: int):
        for i in range(1, duration_s + 1):
            self.env.process(self._bin_event(i))
            yield self.env.timeout(SEC)

    def _bin_event(self, i: int):
        k = self._effective_kind(i)
        actual = target_bin(i)
        reported = ("B" if actual == "A" else "A") if k == "conflict" else actual
        yield self.env.timeout(800 * MS)
        self.buffer.append((self.env.now, i, "sort", 0.0, reported))
        delay_ms = 135 if k == "delay" else 30
        yield self.env.timeout(delay_ms * MS)
        self.buffer.append((self.env.now, i, "bin", 0.0, actual))

    def desired_inputs(self, t_ns: int) -> dict[str, bool]:
        if t_ns >= self.end:
            return {"enable": False, "route_bit": False, "present": False}
        parcel_id, phase = divmod(t_ns, SEC)
        route = target_bin(parcel_id + 1) == "B"
        present = phase < 800 * MS
        return {"enable": True, "route_bit": route, "present": present}

    def step(self, dt_ns: int, plc_outputs: dict[str, bool] | None = None):
        t = min(self.env.now + int(dt_ns), self.end)
        self.env.run(until=t)
        while self.env.peek() == t:
            self.env.step()
        i, phase = divmod(t, SEC)
        pos = 0.0
        if t < self.end and phase < 800 * MS:
            k = self._effective_kind(i + 1)
            x = (phase / SEC) * SPEED_MM_S
            if 300 * MS <= phase < 550 * MS:
                if k == "drift":
                    x += min(phase / MS - 300, 550 - phase / MS) * 0.017
                elif k == "stale":
                    x = 300.0
            noise_scale = 1.5 if (self.live_fault == "noise_shift") else 1.0
            idx = min(t // MS, len(self.noise) - 1)
            pos = float(x + self.noise[idx] * noise_scale)
            self.buffer.append((t, i + 1, "position", pos, ""))
        # Verify PLC output truth-table invariant separately in caller if desired
        _ = plc_outputs
        out, self.buffer = self.buffer, []
        return out, pos

    @property
    def done(self) -> bool:
        return self.env.now >= self.end
