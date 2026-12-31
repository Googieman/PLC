"""Only observations leave the virtual plant. Ground truth is available to the scorer."""

import numpy as np
import simpy

from .. import CFG, MS, SEC


def target(i, scenario):
    return "ABBA"[(i - 1) % 4]


def kind(i, scenario):
    if scenario == "showcase":
        return [
            "delay",
            "conflict",
            "normal",
            "drift",
            "late_conflict",
            "stale",
            "missing",
            "normal",
        ][i % 8]
    if i % 4 != 1:
        return "normal"
    return scenario


def labels(scenario, duration):
    records = []
    for i in range(1, duration + 1):
        k = kind(i, scenario)
        if k not in ("drift", "stale", "conflict", "late_conflict"):
            continue
        t = (i - 1) * SEC
        motion = k in ("drift", "stale")
        records.append(
            {
                "parcel": i,
                "type": "motion" if motion else "destination",
                "kind": k,
                "start": t + (300 if motion else 800) * MS,
                "end": t + (560 if motion else 990) * MS,
            }
        )
    return records


class Conveyor:
    """One parcel enters each second. Sample transit at scan boundaries."""

    def __init__(self, scenario, seed, duration, noise=1.0):
        self.scenario = scenario
        self.end = duration * SEC
        self.env = simpy.Environment()
        self.buffer = []
        self.noise = np.random.default_rng(seed).normal(
            0, CFG["sensor_sigma_mm"] * noise, size=duration * 1000 + 1
        )
        self.env.process(self.arrivals(duration))

    def arrivals(self, duration):
        for i in range(1, duration + 1):
            self.env.process(self.bin_sensor(i))
            yield self.env.timeout(SEC)

    def bin_sensor(self, i):
        k = kind(i, self.scenario)
        actual = target(i, self.scenario)
        reported = ("B" if actual == "A" else "A") if k in ("conflict", "late_conflict") else actual
        yield self.env.timeout(800 * MS)
        self.buffer.append((self.env.now, i, "sort", 0.0, reported))
        if k != "missing":
            yield self.env.timeout((135 if k in ("delay", "late_conflict") else 30) * MS)
            self.buffer.append((self.env.now, i, "bin", 0.0, actual))
        # Expiration uses source time and is visible even if no packet arrived.

    def step(self, dt):
        t = min(self.env.now + int(dt), self.end)
        self.env.run(until=t)
        # Events exactly at t are applied before the sample.
        while self.env.peek() == t:
            self.env.step()
        i, phase = divmod(t, SEC)
        if t < self.end and phase < 800 * MS:
            k = kind(i + 1, self.scenario)
            x = phase / SEC * CFG["speed_mm_s"]
            if 300 * MS <= phase < 550 * MS:
                if k == "drift":
                    x += min(phase / MS - 300, 550 - phase / MS) * 0.017
                elif k == "stale":
                    x = 300.0
            self.buffer.append((t, i + 1, "position", float(x + self.noise[t // MS]), ""))
        out, self.buffer = self.buffer, []
        return out

    @property
    def done(self):
        return self.env.now >= self.end


def simulate(intervals, scenario, seed, duration, noise=1.0):
    plant = Conveyor(scenario, seed, duration, noise)
    for dt in intervals:
        yield from plant.step(dt)
        if plant.done:
            return
    raise ValueError("Timing trace too short for requested observation window")
