"""Phase 2 FastAPI router mounted at /api/p2/* (loopback-only, v1 untouched)."""

from __future__ import annotations

import asyncio
import csv
import io
import json
import sys
import time
import uuid
from typing import Any, Literal

import numpy as np
import pyarrow.parquet as pq
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import MS, PERIOD_NS, RESULTS_P2, ROOT, RUNS_P2, RUNTIME_BY_ID, RUNTIME_MATRIX, SEC
from .adapters import probe_tcp
from .plant import SharedConveyor

sys.path.insert(0, str(ROOT / "src"))
from chronoplc.ids import Monitor  # noqa: E402

router = APIRouter(prefix="/api/p2", tags=["phase2"])

# Active presenter demo sessions held in memory (bounded to avoid leaks)
_SESSIONS: dict[str, dict[str, Any]] = {}


class SessionRequest(BaseModel):
    mode: Literal["replay", "live"] = "replay"
    runtimes: list[str] = Field(default_factory=lambda: [r["id"] for r in RUNTIME_MATRIX], min_length=1, max_length=6)
    scenario: str = "showcase"
    duration_s: int = Field(default=60, ge=10, le=180)
    speed: float = Field(default=1.0, ge=0.5, le=10.0)


class FaultRequest(BaseModel):
    fault: Literal["normal", "drift", "stale", "conflict", "delay", "noise_shift", "net_jitter", "clear"]


def _load_benchmark() -> dict[str, Any] | None:
    p = RESULTS_P2 / "benchmark.json"
    if not p.exists():
        return None
    return json.loads(p.read_text())


def _has_trace(rid: str) -> bool:
    if rid == "classicladder_bare":
        return (ROOT / "recordings" / "test-00.csv").exists()
    return (RUNS_P2 / rid / "test-00.parquet").exists()


def _load_timing_series(rid: str) -> tuple[np.ndarray, np.ndarray | None]:
    if rid == "classicladder_bare":
        arr = np.loadtxt(ROOT / "recordings" / "test-00.csv", skiprows=1, dtype=np.int64, delimiter=",", ndmin=2)
        return arr[:, 1], None
    p = RUNS_P2 / rid / "test-00.parquet"
    if not p.exists():
        return np.full(1200, PERIOD_NS, dtype=np.int64), None
    tab = pq.read_table(p)
    dt = tab["dt_ns"].to_numpy().astype(np.int64)
    rtt = tab["rtt_ns"].to_numpy().astype(np.int64)
    return dt, rtt


@router.get("/runtimes")
def list_runtimes():
    bench = _load_benchmark()
    tmap = {r["runtime"]: r for r in (bench.get("timing_profiles", []) if bench else [])}
    out = []
    for meta in RUNTIME_MATRIX:
        rid = meta["id"]
        online = probe_tcp(meta["host"], meta["port"]) if meta["port"] else _has_trace(rid)
        out.append(
            {
                **meta,
                "online": online,
                "has_trace": _has_trace(rid),
                "profile": tmap.get(rid),
            }
        )
    return out


@router.get("/results")
def get_results():
    bench = _load_benchmark()
    if not bench:
        return {"ready": False, "gate": None, "timing_profiles": [], "same_plc_scores": [], "transfer_matrix": [], "noise_shift_scores": []}
    return {"ready": True, **bench}


@router.get("/export.csv")
def export_csv():
    bench = _load_benchmark()
    if not bench or not bench.get("transfer_matrix"):
        raise HTTPException(404, "No Phase 2 benchmark results yet")
    buf = io.StringIO()
    rows = bench["transfer_matrix"]
    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=chronoplc-phase2-multiplc.csv"},
    )


@router.post("/sessions")
def create_session(req: SessionRequest):
    for rid in req.runtimes:
        if rid not in RUNTIME_BY_ID:
            raise HTTPException(422, f"Unknown runtime: {rid}")
    if len(_SESSIONS) >= 12:
        oldest = min(_SESSIONS.items(), key=lambda kv: kv[1]["created"])[0]
        _SESSIONS.pop(oldest, None)
    sid = uuid.uuid4().hex[:10]
    _SESSIONS[sid] = {
        "id": sid,
        "created": time.time(),
        "mode": req.mode,
        "runtimes": req.runtimes,
        "scenario": req.scenario,
        "duration_s": req.duration_s,
        "speed": req.speed,
        "fault": None if req.scenario != "normal" else "normal",
        "stop": False,
        "seq": 0,
    }
    return {"session_id": sid, "runtimes": req.runtimes, "mode": req.mode, "scenario": req.scenario}


@router.post("/sessions/{sid}/fault")
def inject_fault(sid: str, req: FaultRequest):
    sess = _SESSIONS.get(sid)
    if not sess:
        raise HTTPException(404, "Unknown session")
    sess["fault"] = None if req.fault == "clear" else req.fault
    return {"session_id": sid, "fault": sess["fault"]}


@router.post("/sessions/{sid}/stop")
def stop_session(sid: str):
    sess = _SESSIONS.get(sid)
    if not sess:
        raise HTTPException(404, "Unknown session")
    sess["stop"] = True
    return {"session_id": sid, "stopped": True}


@router.websocket("/stream/{sid}")
async def stream_session(ws: WebSocket, sid: str):
    if ws.headers.get("origin") not in (None, "http://" + ws.headers["host"]):
        await ws.close()
        return
    sess = _SESSIONS.get(sid)
    if not sess:
        await ws.close(code=4404)
        return
    await ws.accept()

    bench = _load_benchmark() or {}
    thresholds_map = bench.get("thresholds", {})
    default_thr = {
        "D1": {"rule": 0.61, "score": None},
        "D2": {"rule": 0.42, "score": None},
        "D3": {"rule": 0.61, "score": 0.28},
        "D4": {"rule": 0.42, "score": 0.20},
    }

    rids = sess["runtimes"]
    plants: dict[str, SharedConveyor] = {}
    monitors: dict[str, Monitor] = {}
    traces: dict[str, tuple[np.ndarray, np.ndarray | None]] = {}
    cursors: dict[str, int] = {}
    last_ev: dict[str, int] = {}
    hbs: dict[str, int] = {}
    seed = 50000

    for rid in rids:
        plants[rid] = SharedConveyor(sess["scenario"], seed, sess["duration_s"])
        monitors[rid] = Monitor(thresholds_map.get(rid, default_thr))
        traces[rid] = _load_timing_series(rid)
        cursors[rid] = 0
        last_ev[rid] = 0
        hbs[rid] = 0

    rng = np.random.default_rng(777)
    frame_idx = 0
    tick_s = max(0.02, 0.1 / float(sess["speed"]))

    try:
        while not sess["stop"]:
            frame_idx += 1
            active_fault = sess.get("fault")
            lanes = []
            all_done = True

            for rid in rids:
                plant = plants[rid]
                if plant.done:
                    continue
                all_done = False
                plant.live_fault = active_fault
                dt_arr, rtt_arr = traces[rid]
                idx = cursors[rid]
                alerts = []
                last_dt_ns = PERIOD_NS
                last_rtt_ns = None
                last_pos = 0.0
                # Advance 10 scans (~100 ms simulated) per WebSocket frame
                for _ in range(10):
                    if plant.done:
                        break
                    dt_val = int(dt_arr[idx % len(dt_arr)])
                    rtt_val = int(rtt_arr[idx % len(rtt_arr)]) if (rtt_arr is not None and len(rtt_arr)) else -1
                    if active_fault == "net_jitter":
                        extra = int(rng.exponential(3.5) * MS)
                        dt_val += extra
                        if rtt_val >= 0:
                            rtt_val += extra
                    cursors[rid] = idx + 1
                    idx += 1
                    hbs[rid] = (hbs[rid] + 1) % 30000
                    obs, pos = plant.step(dt_val)
                    last_dt_ns = dt_val
                    last_rtt_ns = None if rtt_val < 0 else rtt_val
                    last_pos = pos
                    for row in obs:
                        monitors[rid].feed(row)
                    monitors[rid].advance(plant.env.now)

                new_events = monitors[rid].events[last_ev[rid] :]
                last_ev[rid] = len(monitors[rid].events)
                for ev in new_events:
                    if ev["detector"] in ("all", "D4"):
                        alerts.append(
                            {
                                "kind": ev["kind"],
                                "parcel": ev["parcel"],
                                "reason": ev["reason"],
                                "t_s": round(ev["t"] / SEC, 3),
                            }
                        )
                t_now = plant.env.now
                inp = plant.desired_inputs(t_now)
                out_a = bool(inp["enable"] and inp["present"] and not inp["route_bit"])
                out_b = bool(inp["enable"] and inp["present"] and inp["route_bit"])
                lanes.append(
                    {
                        "runtime": rid,
                        "t_s": round(t_now / SEC, 3),
                        "dt_ms": round(last_dt_ns / MS, 3),
                        "rtt_ms": None if last_rtt_ns is None else round(last_rtt_ns / MS, 3),
                        "heartbeat": hbs[rid],
                        "parcel": min(sess["duration_s"], int(t_now // SEC) + 1),
                        "pos_mm": round(last_pos, 1),
                        "present": inp["present"],
                        "gate_a": out_a,
                        "gate_b": out_b,
                        "alerts": alerts,
                        "total_alerts": sum(
                            1 for e in monitors[rid].events if e["detector"] in ("all", "D4") and e["kind"] in ("motion", "destination")
                        ),
                        "warnings": sum(
                            1 for e in monitors[rid].events if e["kind"] == "warning"
                        ),
                    }
                )

            await ws.send_json(
                {
                    "frame": frame_idx,
                    "fault": active_fault,
                    "done": all_done,
                    "lanes": lanes,
                }
            )
            if all_done:
                break
            await asyncio.sleep(tick_s)
    except (WebSocketDisconnect, OSError):
        pass
    finally:
        sess["stop"] = True
        try:
            await ws.close()
        except Exception:
            pass
