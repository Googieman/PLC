"""Acquire local, simulation-only LinuxCNC intervals and a ladder heartbeat."""

import argparse
import contextlib
import datetime
import fcntl
import json
import os
import platform
import shutil
import signal
import subprocess as sp
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".localcnc"
OUT = ROOT / "recordings"
ENV = {**os.environ, "LC_ALL": "C", "RTAPI_FIFO_PATH": str(LOCAL / "rtapi_fifo")}
if (LOCAL / "usr/bin/halcmd").exists():
    ENV.update(
        PATH=str(LOCAL / "usr/bin") + ":" + ENV["PATH"],
        LD_LIBRARY_PATH=f"{LOCAL}/usr/lib:{LOCAL}/usr/lib/x86_64-linux-gnu",
    )


def command(*a):
    return sp.check_output(a, env=ENV, cwd=LOCAL, text=True, timeout=10).strip()


def hal(*a):
    return command("halcmd", *a)


@contextlib.contextmanager
def setup(full=True, *, sorter=False):
    LOCAL.mkdir(exist_ok=True)
    if not all(
        shutil.which(cmd, path=ENV["PATH"])
        for cmd in ["halcmd", "halsampler", "classicladder", "rtapi_app"]
    ):
        raise RuntimeError(
            "Install LinuxCNC user space for new measured captures. Replay remains available."
        )
    with (LOCAL / "capture.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if any(
            sp.run(["pgrep", "-x", name], check=False, stdout=sp.DEVNULL).returncode == 0
            for name in ("rtapi_app", "linuxcnc", "halrun")
        ):
            raise RuntimeError(
                "Another HAL instance is active. Capture requires an idle simulation host."
            )
        conf = (ROOT / ("plc/sorter.hal" if sorter else "plc/scan.hal")).read_text()
        if not full:
            conf = "\n".join(l for l in conf.splitlines() if "sampler" not in l) + "\n"
        (LOCAL / "active.hal").write_text(conf)
        try:
            sp.run(
                ["halcmd", "-f", "active.hal"],
                stdout=sys.stderr,
                env=ENV,
                cwd=LOCAL,
                timeout=10,
                check=True,
            )
            yield
        finally:
            for op in [("stop",), ("unload", "all")]:
                sp.run(["halcmd", *op], env=ENV, cwd=LOCAL, timeout=5, check=False)


def validate(seq, dt, count, prev):
    if dt <= 0 or seq != prev[0] + 1 or count != prev[1] + 1 or count != seq + 1:
        raise ValueError(f"invalid sample {seq},{dt},{count} after {prev}")


def samples(n):
    with sp.Popen(
        ["stdbuf", "-oL", "halsampler", "-t", "-n", str(n + 1)],
        cwd=LOCAL,
        env=ENV,
        stdout=sp.PIPE,
        text=True,
    ) as p:
        try:
            prev = None
            for row in p.stdout:
                seq, dt, count = map(int, row.split())
                if prev is not None:
                    validate(seq, dt, count, prev)
                    yield seq, dt, count
                elif (seq, count) != (0, 1):
                    raise ValueError("missing initial heartbeat")
                prev = seq, count
            if prev != (n, n + 1) or p.wait() != 0 or int(hal("getp", "sampler.0.overruns")):
                raise ValueError("incomplete recording")
        finally:
            if p.poll() is None:
                p.terminate()


def collect(path, n):
    tmp = path.with_suffix(".partial")
    with setup(), tmp.open("w") as f:
        f.write("seq,dt_ns,ladder_count\n")
        for vals in samples(n):
            print(*vals, sep=",", file=f)
    tmp.replace(path)


def pilot():
    d = OUT / "pilot"
    d.mkdir(exist_ok=True, parents=True)
    data = []
    for i, full in enumerate([False, True, True, False, False, True]):
        with setup(full):
            if full:
                list(samples(240))
            else:
                time.sleep(2.4)
            hal("stop")
            row = {
                "full": full,
                "count": int(hal("getp", "classicladder.0.s32out-00")),
                "peak_ns": int(hal("getp", "timedelta.0.max")),
                "min_ns": int(hal("getp", "timedelta.0.min")),
                "thread": hal("show", "thread"),
            }
            data.append(row)
            print(row, flush=True)
    (d / "overhead.json").write_text(json.dumps(data, indent=2))
    collect(d / "accepted.csv", 500)
    lines = (d / "accepted.csv").read_text().splitlines()
    (d / "synthetic_gap.csv").write_text("\n".join(lines[:5] + lines[6:9]) + "\n")


def record():
    OUT.mkdir(exist_ok=True)
    meta = OUT / "host.json"
    if not meta.exists():
        meta.write_text(
            json.dumps(
                {
                    "platform": platform.platform(),
                    "cpu": next(
                        l.split(":")[1].strip()
                        for l in Path("/proc/cpuinfo").read_text().splitlines()
                        if "model name" in l
                    ),
                    "start": datetime.datetime.now().astimezone().isoformat(),
                    "period_ns": 10000000,
                    "updates": 6000,
                    "release": "Debian linuxcnc-uspace 2.9.4-2+deb13u1, POSIX simulation"
                    if (LOCAL / "linux.deb").exists()
                    else "system installation",
                    "governor": Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
                    .read_text()
                    .strip()
                    if Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor").exists()
                    else "unknown",
                    "notes": "Shared development laptop. Other activity was not isolated.",
                },
                indent=2,
            )
        )
    for i in range(10):
        for group in ("fit", "cal", "test"):
            name = OUT / f"{group}-{i:02d}.csv"
            if name.exists():
                continue
            for attempt in range(3):
                start = datetime.datetime.now().astimezone().isoformat()
                print(start, name, flush=True)
                try:
                    collect(name, 6000)
                    break
                except (ValueError, sp.SubprocessError) as e:
                    with (OUT / "excluded.log").open("a") as f:
                        print(start, name, repr(e), file=f)
                    if attempt == 2:
                        raise
                    time.sleep(1)
            with (OUT / "sessions.csv").open("a") as f:
                print(
                    name.name,
                    start,
                    datetime.datetime.now().astimezone().isoformat(),
                    sep=",",
                    file=f,
                )


if __name__ == "__main__":

    def terminate(*_):
        raise SystemExit(143)

    signal.signal(signal.SIGTERM, terminate)
    p = argparse.ArgumentParser()
    p.add_argument("task", choices=["pilot", "record"])
    args = p.parse_args()
    {"pilot": pilot, "record": record}[args.task]()
