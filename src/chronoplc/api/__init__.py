"""Loopback-only dashboard. Workers continue independently of web clients."""

import asyncio
import csv
import io
import json
from typing import Literal

import pyarrow.parquet as pq
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .. import CFG, ROOT, RUNS
from .. import storage as store
from ..lab import Session, simulate
from ..runner import observations, plan

app = FastAPI(title="ChronoPLC", docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.middleware("http")
async def local(request: Request, call_next):
    if request.method == "POST" and (
        request.headers.get("origin") not in (None, "http://" + request.headers["host"])
        or request.headers.get("content-type") != "application/json"
    ):
        return Response("Local JSON requests only", 403)
    if request.method == "POST":
        length = request.headers.get("content-length", "")
        if not length.isdecimal() or len(length) > 5 or int(length) > 8192:
            return Response("Bounded local requests only", 413)
    return await call_next(request)


class Job(BaseModel):
    mode: Literal["live", "study", "demo"]
    models: list[str] = Field(default=["reference"], min_length=1, max_length=5)
    scenarios: list[str] = Field(default=["showcase"], min_length=1, max_length=6)
    repeats: int = Field(default=1, ge=1, le=10)
    duration: int = Field(default=30, ge=10, le=59)


def lookup(i):
    r = store.get(i)
    if not r:
        raise HTTPException(404, "Unknown run")
    return r


@app.get("/api/runs")
def runs():
    return [{k: v for k, v in r.items() if k != "summary"} for r in store.runs()]


@app.post("/api/batches")
def enqueue(j: Job):
    if (
        set(j.models) - set(CFG["models"])
        or set(j.scenarios) - set(CFG["scenarios"] + ["showcase"])
        or len(set(j.models)) != len(j.models)
        or len(set(j.scenarios)) != len(j.scenarios)
    ):
        raise HTTPException(422, "Choose unique supported configurations")
    if j.mode == "live" and (len(j.scenarios) != 1 or j.repeats != 1):
        raise HTTPException(422, "One scenario per live capture")
    if not (RUNS / "study.json").exists():
        raise HTTPException(409, "Calibrate first")
    if sum(r["status"] == "queued" for r in store.runs()) >= 300:
        raise HTTPException(409, "Queue full")
    return store.enqueue(plan(j.mode, j.models, j.scenarios, j.repeats, j.duration))


@app.post("/api/retry/{batch}")
def retry(batch: str):
    return {"queued": store.retry(batch)}


@app.get("/api/runs/{i}")
def details(i: str):
    r = lookup(i)
    if r["status"] != "complete":
        return {"run": r}
    p = store.folder(r)
    obs = observations(p)
    return {
        "run": r,
        "elapsed": r["duration"],
        "observations": obs,
        "intervals": pq.read_table(p / "timing.parquet")["dt_ns"].to_pylist(),
        "events": store.load(p / "events.json"),
        "summary": store.load(p / "summary.json"),
        "partial": False,
    }


def results():
    for r in store.runs():
        if r["status"] != "complete":
            continue
        s = json.loads(r["summary"])
        for d, row in s["scores"].items():
            yield {
                k: r[k]
                for k in ("id", "batch", "mode", "model", "scenario", "rep", "seed", "duration")
            } | dict(detector=d, **s["timing"], **row)


@app.get("/api/results")
def metrics():
    return list(results())


@app.get("/api/summary.csv")
def export():
    rows = list(results())
    if not rows:
        raise HTTPException(404)
    f = io.StringIO()
    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return Response(
        f.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=chronoplc-results.csv"},
    )


def read_updates(i, seq):
    r = store.get(i)
    if not r or r["status"] != "running" or r["mode"] != "live":
        return r, []
    path = store.folder(r).with_name(str(r["attempt"]) + ".partial") / "stream.jsonl"
    try:
        with path.open() as f:
            lines = [json.loads(s) for s in f if s.endswith("\n")]
        return r, [u for u in lines if u["seq"] > seq]
    except FileNotFoundError:
        return r, []


@app.websocket("/api/stream/{i}")
async def stream(ws: WebSocket, i: str, after: int = 0):
    if ws.headers.get("origin") not in (None, "http://" + ws.headers["host"]):
        await ws.close()
        return
    await ws.accept()
    try:
        previous = None
        while True:
            r, updates = await run_in_threadpool(read_updates, i, after)
            status = r["status"] if r else "missing"
            if status != previous:
                await ws.send_json({"status": status})
                previous = status
            if status not in ("queued", "running"):
                break
            for u in updates:
                await ws.send_json(u)
                after = u["seq"]
            await asyncio.sleep(0.15 if status == "running" else 0.5)
        await ws.close()
    except (WebSocketDisconnect, OSError):
        pass


@app.post("/api/lab")
def lab(session: Session):
    try:
        return simulate(session)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


try:
    from phase2.api import router as phase2_router

    app.include_router(phase2_router, include_in_schema=False)
except Exception:
    pass

if (ROOT / "web/dist").is_dir():
    app.mount("/", StaticFiles(directory=ROOT / "web/dist", html=True), name="dashboard")
