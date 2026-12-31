"""Snapshot the completed local study, built-in demo and source for submission."""

import sqlite3
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "runs"


def sources():
    for path in (
        "README.md",
        "chrono",
        "pyproject.toml",
        "requirements.txt",
        ".gitignore",
        "web/index.html",
        "web/package.json",
        "web/package-lock.json",
        "web/tsconfig.json",
        "web/circuit.test.mjs",
    ):
        yield ROOT / path
    for directory in (
        "src",
        "plc",
        "web/src",
        "scripts",
        "docs",
        "results",
        "recordings",
        "configs",
        "tests",
        "examples",
    ):
        for path in sorted((ROOT / directory).rglob("*")):
            if (
                path.is_file()
                and "__pycache__" not in path.parts
                and path.suffix not in (".partial", ".pyc")
            ):
                yield path


def package():
    import json

    output = ROOT / "ChronoPLC.zip"
    benchmark = json.loads((LIB / "benchmark.json").read_text())
    demo = json.loads((ROOT / "examples/demo/manifest.json").read_text())["run"]
    with tempfile.TemporaryDirectory() as tmp:
        index = Path(tmp) / "index.sqlite"
        db = sqlite3.connect(index)
        with sqlite3.connect(f"file:{LIB / 'index.sqlite'}?mode=ro", uri=True) as source:
            source.backup(db)
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("DELETE FROM runs WHERE batch!=? AND id!=?", (benchmark["batch"], demo["id"]))
        db.commit()
        db.execute("VACUUM")
        runs = db.execute("SELECT id,attempt,status FROM runs").fetchall()
        db.close()
        if len(runs) != 251 or any(status != "complete" for _, _, status in runs):
            raise ValueError("A complete study and a demo are required")
        with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=6) as z:
            z.write(index, "ChronoPLC/runs/index.sqlite")
            for path in [*sources(), LIB / "study.json", LIB / "benchmark.json"]:
                z.write(path, Path("ChronoPLC") / path.relative_to(ROOT))
            for key, attempt, _ in runs:
                folder = LIB / key / str(attempt)
                for path in sorted(folder.iterdir()):
                    z.write(path, Path("ChronoPLC") / path.relative_to(ROOT))
    with ZipFile(output) as z:
        if z.testzip() is not None:
            raise ValueError("Archive CRC failure")
        print(output, len(z.namelist()), "files", output.stat().st_size, "bytes")


if __name__ == "__main__":
    package()
