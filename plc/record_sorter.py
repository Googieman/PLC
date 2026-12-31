"""Record a local simulation of presence and route selection with two coils."""

import csv
import hashlib
import time

from plc import capture as c


def record():
    rows = []
    with c.setup(sorter=True):
        for i in range(12):
            c.hal("sets", "flag1", str(int("ABBA"[i % 4] == "B")))
            time.sleep(0.16)
            c.hal("sets", "flag0", "1")
            time.sleep(0.64)
            c.hal("sets", "flag0", "0")
            time.sleep(0.18)
        count = int(c.hal("getp", "classicladder.0.s32out-00"))
        raw = c.command("halsampler", "-t", "-n", str(count))
        if int(c.hal("getp", "sampler.0.overruns")):
            raise ValueError("Overrun")
    for i, line in enumerate(raw.splitlines()):
        seq, dt, hb, p, b, x, y = map(int, line.split())
        if seq != i or hb != i + 1 or (i and dt <= 0):
            raise ValueError(line)
        if i:
            rows.append([seq, dt, hb, p, b, x, y])
    if len(rows) != count - 1:
        raise ValueError("Short capture")
    print(len(rows), sum(x != p * (1 - b) or y != p * b for _, _, _, p, b, x, y in rows))
    print({tuple(r[3:]) for r in rows})
    with (c.ROOT / f"recordings/sorter-{time.time_ns()}.csv").open("x") as f:
        w = csv.writer(f)
        w.writerow(["seq", "dt_ns", "heartbeat", "present", "select_b", "coil_a", "coil_b"])
        w.writerows(rows)
    print(hashlib.sha256((c.ROOT / "plc/sorter.clp").read_bytes()).hexdigest())


if __name__ == "__main__":
    record()
