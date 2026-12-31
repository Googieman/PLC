"""Validated sample spacings. A reference trace is never used to fit a model."""

from functools import lru_cache

import numpy as np

from .. import CFG, MS, PERIOD, RAW


def validate(path, expected=None):
    a = np.loadtxt(path, skiprows=1, dtype=np.int64, delimiter=",", ndmin=2)
    if a.shape[1] != 3 or not len(a) or (expected and len(a) != expected):
        raise ValueError(f"Incomplete trace: {path}")
    if not (
        np.array_equal(a[:, 0], np.arange(1, len(a) + 1))
        and np.array_equal(a[:, 2], a[:, 0] + 1)
        and np.all(a[:, 1] > 0)
    ):
        raise ValueError(f"Unaligned sample, nonpositive interval or sequence gap: {path}")
    return a[:, 1]


@lru_cache(maxsize=64)
def trace(split, i):
    arr = validate(RAW / f"{split}-{i:02}.csv", CFG["updates_per_trace"])
    arr.setflags(write=False)
    return arr


def lag(a, k=1):
    if len(a) <= k or np.ptp(a[k:]) == 0 or np.ptp(a[:-k]) == 0:
        return None
    return float(np.corrcoef(a[k:], a[:-k])[0, 1])


def describe(a):
    late = a > PERIOD + CFG["late_tolerance_ms"] * MS
    boundaries = np.diff(np.r_[0, late, 0])
    bursts = np.flatnonzero(boundaries == -1) - np.flatnonzero(boundaries == 1)
    return {
        "median_ms": float(np.median(a) / MS),
        "p99_ms": float(np.percentile(a, 99) / MS),
        "jitter_ms": float(np.std(a) / MS),
        "max_ms": float(np.max(a) / MS),
        "lag1": lag(a),
        "late_pct": 100 * float(late.mean()),
        "late_bursts": len(bursts),
        "longest_late_run": int(bursts.max(initial=0)),
        "pairs_per_1000": 1000 * float((late[1:] & late[:-1]).mean()),
    }


def choose_block(fit):
    # Stop after short-range dependencies decay. Bound the block length for short runs.
    ac = [np.median([abs(lag(t, k) or 0) for t in fit]) for k in range(1, 34)]
    return next((max(4, 2 * k) for k in range(1, 32) if max(ac[k - 1 : k + 2]) < 0.05), 64)


def generate(model, repeat, seed, block=8):
    rng = np.random.default_rng(seed)
    n = CFG["updates_per_trace"]
    if model == "fixed":
        return np.full(n, PERIOD, dtype=np.int64)
    if model == "reference":
        return trace("test", repeat)
    if model == "recorded":
        return trace("fit", repeat)
    if model == "shuffled":
        return rng.permutation(trace("fit", repeat))
    pool = np.stack([trace("fit", j) for j in range(CFG["traces_per_split"])])
    if model == "independent":
        return rng.choice(pool.ravel(), n)
    if model != "correlated":
        raise ValueError(model)
    count = (n + block - 1) // block
    rows = rng.integers(len(pool), size=count)
    start = rng.integers(n - block + 1, size=count)
    return pool[rows[:, None], start[:, None] + np.arange(block)].ravel()[:n]
