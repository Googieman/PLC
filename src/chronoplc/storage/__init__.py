"""Local durable queue. The database is the commit point for completed runs."""

import contextlib
import json
import os
import sqlite3
import time
import uuid

from .. import RUNS


@contextlib.contextmanager
def db():
    RUNS.mkdir(exist_ok=True, parents=True)
    con = sqlite3.connect(RUNS / "index.sqlite", timeout=20)
    con.row_factory = sqlite3.Row
    try:
        with con:
            yield con
    finally:
        con.close()


def init():
    with db() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS runs(
           id TEXT PRIMARY KEY, batch TEXT, created REAL, status TEXT, attempt INTEGER DEFAULT 0,
           mode TEXT, model TEXT, scenario TEXT, rep INTEGER, seed INTEGER, duration INTEGER,
           noise REAL, note TEXT, summary TEXT, updated REAL);
        CREATE INDEX IF NOT EXISTS status_idx ON runs(status);
        CREATE INDEX IF NOT EXISTS batch_idx ON runs(batch);
        """)


def enqueue(jobs):
    batch = uuid.uuid4().hex[:12]
    ids = []
    now = time.time()
    with db() as c:
        for job in jobs:
            i = uuid.uuid4().hex[:12]
            ids.append(i)
            c.execute(
                """INSERT INTO runs(id,batch,created,status,mode,model,scenario,rep,seed,duration,noise,updated)
            VALUES(?,?,?,'queued',?,?,?,?,?,?,?,?)""",
                (i, batch, now, *job, now),
            )
    return {"batch": batch, "ids": ids}


def recover():
    with db() as c:
        c.execute(
            "UPDATE runs SET status='interrupted', note='Worker stopped before commit' WHERE status='running'"
        )


def claim():
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT id FROM runs WHERE status='queued' ORDER BY rowid LIMIT 1"
        ).fetchone()
        if not row:
            return None
        c.execute(
            "UPDATE runs SET status='running', attempt=attempt+1,note=NULL,updated=? WHERE id=?",
            (time.time(), row[0]),
        )
        return dict(c.execute("SELECT * FROM runs WHERE id=?", (row[0],)).fetchone())


def get(i):
    with db() as c:
        row = c.execute("SELECT * FROM runs WHERE id=?", (i,)).fetchone()
        return dict(row) if row else None


def finish(i, status, summary=None, note=None):
    with db() as c:
        c.execute(
            "UPDATE runs SET status=?,summary=?,note=?,updated=? WHERE id=?",
            (
                status,
                json.dumps(summary, allow_nan=False) if summary else None,
                note,
                time.time(),
                i,
            ),
        )


def retry(batch):
    with db() as c:
        return c.execute(
            "UPDATE runs SET status='queued' WHERE batch=? AND status IN ('interrupted','invalid')",
            (batch,),
        ).rowcount


def runs(batch=None):
    with db() as c:
        rs = c.execute(
            "SELECT * FROM runs " + ("WHERE batch=?" if batch else "") + " ORDER BY rowid DESC",
            (batch,) if batch else (),
        ).fetchall()
        return [dict(x) for x in rs]


def folder(r):
    return RUNS / r["id"] / str(r["attempt"])


def write(path, obj):
    tmp = path.with_suffix(".new")
    tmp.write_text(json.dumps(obj, allow_nan=False, indent=2))
    os.replace(tmp, path)


def load(path):
    return json.loads(path.read_text())
