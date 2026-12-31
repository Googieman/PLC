import argparse
import signal
import sys

from . import CFG, RUNS
from . import storage as store
from .runner import plan, replay, setup_study, work


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "cmd",
        choices=["calibrate", "benchmark", "worker", "drain", "serve", "verify", "analyse", "demo"],
    )
    parser.add_argument("--batch")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    def terminate(*_):
        raise SystemExit(143)

    signal.signal(signal.SIGTERM, terminate)
    store.init()
    if args.cmd == "calibrate":
        study = setup_study()
        store.write(RUNS / "study.json", study)
        print(study["thresholds"], "block length", study["block"])
    elif args.cmd in ("benchmark", "demo"):
        if not (RUNS / "study.json").exists():
            parser.error("Run calibrate first")
        jobs = (
            plan("study", CFG["models"], CFG["scenarios"], CFG["traces_per_split"])
            if args.cmd == "benchmark"
            else plan("demo", ["reference"], ["showcase"], 1, 30)
        )
        b = store.enqueue(jobs)
        print(b["batch"], flush=True)
        if args.cmd == "benchmark":
            store.write(RUNS / "benchmark.json", b)
        work(once=True)
        if any(r["status"] != "complete" for r in store.runs(b["batch"])):
            sys.exit("Incomplete runs")
    elif args.cmd in ("worker", "drain"):
        work(args.cmd == "drain")
    elif args.cmd == "verify":
        rs = store.runs(args.batch)
        if not rs:
            parser.error("No runs")
        for r in rs:
            if r["status"] != "complete":
                sys.exit("Incomplete runs")
            replay(r)
        print("Exact replay verified:", len(rs))
    elif args.cmd == "analyse":
        from .analysis import analyse

        analyse(args.batch or store.load(RUNS / "benchmark.json")["batch"])
    else:
        import uvicorn

        uvicorn.run("chronoplc.api:app", host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
