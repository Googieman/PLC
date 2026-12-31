"""Unified PLC-agnostic D5 Adaptive Monitor (Phase 2B candidate).

Zero per-PLC branches: auto-estimates baseline motion residual scale from an
online MAD window so sensor noise drift does not blow up false alarms, while
using actual elapsed time (Δt) and keeping independent bin cross-checks.
"""

from __future__ import annotations

from collections import deque

import numpy as np

from . import MS, SEC
from .plant import SPEED_MM_S


class AdaptiveMonitor:
    """Single unified D5 detector designed for any PLC runtime."""

    def __init__(self, k_inst: float = 4.8, k_lag: float = 4.8, window_ms: int = 100, confirmation_ms: int = 80):
        self.k_inst = k_inst
        self.k_lag = k_lag
        self.window_ms = window_ms
        self.confirmation_ms = confirmation_ms
        self.last: tuple[int, int, float] | None = None
        self.pos_hist: deque[tuple[int, float]] = deque()
        self.history: deque[float] = deque(maxlen=600)
        self.pending: dict[int, list] = {}
        self.triggered: set[int] = set()
        self.events: list[dict] = []
        self.t = -1
        self.obs_seq = 0
        self.sigma_floor = 0.08 * np.sqrt(2.0)  # minimum physical step-noise floor (mm)

    def _sigma(self) -> float:
        if len(self.history) < 80:
            return self.sigma_floor
        arr = np.fromiter(self.history, dtype=np.float64)
        med = float(np.median(arr))
        mad = float(np.median(np.abs(arr - med)))
        return max(mad * 1.4826, self.sigma_floor)

    def _emit(self, t: int, parcel: int, kind: str, reason: str, value=None, limit=None):
        self.events.append(
            {
                "t": int(t),
                "parcel": int(parcel),
                "detector": "D5",
                "kind": kind,
                "reason": reason,
                "value": value,
                "limit": limit,
                "observation_seq": self.obs_seq,
            }
        )

    def advance(self, t: int, inclusive: bool = True):
        self.t = t
        for i, entry in self.pending.items():
            deadline = entry[1]
            if not entry[2] and (t > deadline or (inclusive and t == deadline)):
                self._emit(deadline, i, "warning", "Bin confirmation overdue")
                entry[2] = True

    def feed(self, row):
        t, i, op, x, b = row
        self.advance(t, False)
        self.obs_seq += 1
        if op == "position":
            prev = self.last
            self.last = (t, i, x)
            if prev is None or prev[1] != i:
                self.pos_hist.clear()
                self.pos_hist.append((t, x))
                return
            elapsed = t - prev[0]
            if elapsed <= 0:
                return
            signed_err = (x - prev[2]) - SPEED_MM_S * elapsed / SEC
            err = abs(signed_err)
            sigma = self._sigma()
            # Multi-step signed displacement check over ~100 ms window cancels random noise
            # while preserving coherent slow drift (x(t) - x(t-W) - v*W).
            lag_err = 0.0
            cutoff = t - self.window_ms * MS
            while len(self.pos_hist) > 1 and self.pos_hist[1][0] <= cutoff:
                self.pos_hist.popleft()
            if self.pos_hist and self.pos_hist[0][0] <= cutoff:
                t0, x0 = self.pos_hist[0]
                lag_err = abs((x - x0) - SPEED_MM_S * (t - t0) / SEC)
            self.pos_hist.append((t, x))
            # Update online noise scale strictly from clean non-anomalous residuals
            if err < 3.5 * sigma and lag_err < 3.5 * sigma:
                self.history.append(signed_err)
            if i in self.triggered:
                return
            lim_inst = self.k_inst * sigma
            lim_lag = self.k_lag * sigma
            hit_inst = err > lim_inst
            hit_lag = lag_err > lim_lag
            if hit_inst or hit_lag:
                reason = (
                    "Instant + coherent drift deviation"
                    if (hit_inst and hit_lag)
                    else ("Adaptive movement jump" if hit_inst else "Coherent multi-scan drift")
                )
                self._emit(
                    t,
                    i,
                    "motion",
                    reason,
                    float(err if hit_inst else lag_err),
                    float(lim_inst if hit_inst else lim_lag),
                )
                self.triggered.add(i)
        elif op == "sort":
            self.pending[i] = [b, t + self.confirmation_ms * MS, False]
        elif op == "bin":
            entry = self.pending.pop(i, None)
            if entry is None:
                return
            if b != entry[0]:
                self._emit(t, i, "destination", f"Reported {entry[0]}, observed {b}")
            elif entry[2]:
                self._emit(t, i, "resolved", f"Late confirmation · Bin {b}")
            else:
                self._emit(t, i, "verified", f"Bin {b} confirmed")

    def run(self, observations, end_ns: int):
        for row in observations:
            self.feed(row)
        self.advance(end_ns)
        return self.events
