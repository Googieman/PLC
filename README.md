# ChronoPLC

A defensive simulation study of how the assumed PLC scan period changes the apparent reliability of intrusion detectors on industrial control loops.

ChronoPLC measures the real update cadence of a LinuxCNC ClassicLadder counter thread on a local HAL simulation, then replays that timing against a SimPy conveyor twin. The same stream of observations is fed to several independent detectors; a separate scorer evaluates their decisions and gates them against published thresholds.

> **Scope.** This is a defensive research/simulation project. ClassicLadder provides the update cadence and SimPy models the sorting plant. Reported intervals describe one software environment. They cannot establish equivalence to a physical PLC or attribute an anomaly to an attacker.

---

## How it works

1. **Record** — a LinuxCNC user-space installation runs a ClassicLadder counter program under a cyclic HAL simulation; the recorder captures thread timing traces, host details and session logs (`plc/`, `recordings/`). Live capture needs no root privileges or connected equipment and only binds to loopback.
2. **Twin** — a SimPy conveyor model produces observations with the recorded scan-period characteristics (timing generators live in `src/chronoplc/timing/`). The PLC program, timing records and protocol revision are pinned by checksums (`configs/protocol.json`).
3. **Detect** — detectors watch the observation stream for anomalous behavior without access to internal instruction paths.
4. **Score** — an independent scorer evaluates each detector decision against labels, and `verify` / `analyse` re-check saved timing, observations, decisions and scores end-to-end.

A React/TypeScript web dashboard (local assets, loopback HTTP on port 8765) exposes the monitor, experiments, a research tab with the published results, an interactive PLC lab for fault injection, and — in Phase 2 — a Multi-PLC comparison view.

## Repository layout

| Location | Contents |
|---|---|
| `plc/` | ClassicLadder counter program, HAL configuration and recorder |
| `recordings/` | Measured timing traces, host details, session log, pilot data |
| `configs/protocol.json` | Study settings, scenarios and seeds |
| `src/chronoplc/` | Timing generators, SimPy twin, IDS detectors, scorer, storage, queue, API and analysis |
| `web/src/` | React, TypeScript, SVG conveyor and responsive styling |
| `runs/`, `results/` | Run evidence (SQLite index) and the published research batch with tables and figures |
| `examples/demo/` | Standalone replay evidence used by the reproduction checker |
| `tests/`, `scripts/` | Unit, integration, replay, browser and lab checks |
| `docs/` | Report (PDF), protocol, simulator wiring docs, demo guide |
| `phase2/`, `runs_p2/`, `results_p2/` | Multi-PLC simulation harness, run evidence and Phase 2 results |

## Quick start

Requires Linux, Bash, uv, Node and npm. Tested with Python 3.12.16, Node 26.13.1 and npm 11.20.0. An internet connection is needed for uncached packages.

```bash
scripts/setup.sh          # installs Python + frontend deps, builds the web client
.venv/bin/pytest -q       # unit / integration / replay tests
.venv/bin/python scripts/reproduce.py   # full reproduction check
scripts/start.sh          # worker + dashboard on http://127.0.0.1:8765/
```

If your zip extractor removed executable permissions, run `chmod +x chrono scripts/*.sh` first. The dashboard uses a local queue: `./chrono worker` owns the durable job queue, `./chrono serve` runs the API and web client; restart the worker after interruption and use **Resume batch** for interrupted jobs.

### Re-running the benchmark

The reproduction command replays the demonstration, refits timing and calibrates detectors from the supplied recordings, then compares all 100 detector evaluations against `results/evaluations.csv`. For the full study (1,000 evaluations, sensitivity tests, published tables):

```bash
.venv/bin/python scripts/reproduce.py --full
```

To keep an independent run library and plots, point the environment variables at fresh directories:

```bash
export CHRONO_RUNS="$PWD/artifacts/repeat/runs"
export CHRONO_RESULTS="$PWD/artifacts/repeat/results"
./chrono calibrate && ./chrono benchmark && ./chrono demo
./chrono verify        # re-runs plant + IDS, fails on unfinished runs
./chrono analyse       # regenerates tables and figures
PORT=8767 scripts/start.sh
```

### Optional new measurements

Live timing requires a LinuxCNC user-space installation with ClassicLadder, timedelta, sampler, halsampler and POSIX simulation support. `scripts/bootstrap-linuxcnc.sh` downloads checksum-pinned Debian packages into `.localcnc/` without root privileges. Use a dedicated idle simulation host: the recorder checks for an existing HAL instance and holds a local lock. For new datasets, use a separate project copy with empty `recordings/`, separate run/results directories and a stopped worker.

## Phase 2 — Multi-PLC simulation & unified IDS benchmark

Phase 2 extends the study from one runtime to five PLC execution environments sharing one conveyor plant (`phase2/plant.py`), each exposed over its native protocol and scanned at a common 10 ms period:

| Runtime | Architecture | Protocol | Role |
|---|---|---|---|
| LinuxCNC ClassicLadder | Cyclic HAL ladder | HAL | v1 baseline |
| OpenPLC v3 (Podman) | IEC 61131-3 ST | Modbus TCP | containerized |
| OpenPLC v3 (Loaded) | IEC 61131-3 ST | Modbus TCP | CPU-throttled edge (0.5 cores) |
| Beremiz / MatIEC | Compiled ANSI C | Modbus TCP | native cyclic |
| 4diac FORTE | Event-driven C++ (IEC 61499) | FBDK TCP | unseen holdout |

Scenarios (`normal`, `delay`, `drift`, `stale`, `conflict`, `noise_shift`, `net_jitter`) are replayed per runtime; detectors are calibrated on one PLC and gated on cross-PLC transfer, false alarms per 1,000 scans, recall and noise-shift robustness (criteria: FA/1k ≤ 35, recall ≥ 0.8, transfer multiplier ≤ 2.0, noise-shift FA/1k ≤ 100).

Published outcome (`results_p2/gate.json`): detector **D4 fails** the gate on all five runtimes — chiefly from noise-shift false alarms (~810/1k on the baseline) and degraded cross-PLC transfer — while the adaptive monitor **D5 passes 5/5**, including the unseen FORTE holdout (FA = 0, recall = 1.0 everywhere). Supporting evidence: `results_p2/benchmark.json`, per-runtime score CSVs, `transfer_matrix.csv` and the `multiplc-*.png` figures.

Phase 2 runtimes are managed with:

```bash
scripts/phase2/run-runtimes.sh   # start / stop all five runtimes (pids + logs in runs_p2/pids)
.venv-p2/bin/python -m pytest tests/test_phase2.py -q
```

Phase 2 dependencies are isolated in `.venv-p2` (`requirements-phase2.txt`: pymodbus, numpy, pyarrow, simpy, scipy, asyncua), keeping the v1 environment pin-exact.

## Reproducibility

- `./chrono verify` re-runs the plant and IDS and checks saved timing, observations, decisions, labels and scores; it fails on unfinished runs.
- Program/CSV checksums in `src/chronoplc/lab.py` identify the approved baseline recording; protocol revisions must not be mixed in one directory.
- The published report is regenerated from the reviewed source `docs/REPORT.md`; the renderer typesets the reviewed interpretation and does not rewrite findings.

## Documentation

| Document | Contents |
|---|---|
| [docs/REPORT.pdf](docs/REPORT.pdf) | Reviewed research report |
| [docs/PROTOCOL.md](docs/PROTOCOL.md) | Study protocol and data dictionary |
| [docs/SIMULATOR.md](docs/SIMULATOR.md) | Wiring, ladder logic and live faults |
| [docs/DEMO.md](docs/DEMO.md) | Demonstration guide |

## Safety notes

- This project never controls physical equipment. The HTTP service binds to loopback and assumes a trusted local user.
- New live recordings start/unload a HAL simulation — do not run another HAL application concurrently or use this on a machine controlling equipment.
- Fault injection stays inside the simulation: no fault reaches HAL, and the lab compares an in-memory program variant without executing modified code.
