"""Paired study summaries. The resampling unit is an independent recording, never a scan."""

import itertools
import json

import numpy as np
import pandas as pd
from scipy.stats import wasserstein_distance

from .. import CFG, RESULTS, SEED, storage
from ..ids import Monitor, score
from ..runner import replay, validate_study
from ..timing import describe, generate, trace
from ..twin import labels, simulate

NAMES = {
    "fixed": "Fixed",
    "independent": "Independent",
    "recorded": "Recorded",
    "correlated": "Blocks",
    "reference": "Reference",
}
COLORS = ["#6450cc", "#257899", "#11947c", "#da8634"]


def interval(vals):
    x = np.asarray(vals, dtype=float)
    x = x[np.isfinite(x)]
    if not len(x):
        return [np.nan] * 3
    # Fixed seed keeps identical pairs aligned for all metrics.
    rng = np.random.default_rng(SEED)
    b = rng.choice(x, (5000, len(x))).mean(axis=1)
    return [float(x.mean()), *np.percentile(b, [2.5, 97.5])]


def pool(df, keys):
    counts = [
        "clean",
        "false",
        "detected",
        "incidents",
        "missed",
        "unmatched",
        "alerts",
        "warnings",
        "motion",
        "destination",
        "open_warnings",
    ]
    g = df.groupby(keys, sort=False)
    a = g[counts].sum()
    a["fa1000"] = 1000 * a.false / a.clean
    a["recall"] = a.detected / a.incidents
    a["precision"] = a.detected / a.alerts
    a["f1"] = 2 * a.detected / (a.alerts + a.incidents)
    a["mean_median_delay_ms"] = g.delay_ms.mean()
    return a.reset_index()


def paired(df):
    blocks = pool(df, ["model", "detector", "rep"])
    diff = []
    for d in CFG["detectors"]:
        sub = blocks[blocks.detector == d].set_index("rep").sort_index()
        ref = sub[sub.model == "reference"]
        for model in CFG["models"][:-1]:
            for metric in ("fa1000", "recall", "mean_median_delay_ms", "precision", "f1"):
                delta = sub[sub.model == model][metric] - ref[metric]
                mean, lo, hi = interval(delta)
                diff.append(
                    {
                        "detector": d,
                        "model": model,
                        "metric": metric,
                        "mean": mean,
                        "low": lo,
                        "high": hi,
                        "n": delta.count(),
                    }
                )
    return pd.DataFrame(diff), blocks


def timing_table(n, block):
    rows = []
    for i in range(n):
        ref = trace("test", i)
        for m in CFG["models"]:
            a = generate(m, i, SEED + 8000 + i, block)
            rows.append(
                dict(rep=i, model=m, **describe(a), distance_us=wasserstein_distance(a, ref) / 1e3)
            )
    return pd.DataFrame(rows)


def sensitivity(study):
    out = []
    n = CFG["traces_per_split"]
    for i in range(n):
        for k in ("ordered", "shuffled", "higher_noise", "reference"):
            for perm in range(5 if k == "shuffled" else 1):
                a = generate(
                    {"ordered": "recorded", "shuffled": "shuffled"}.get(k, "reference"),
                    i,
                    SEED + i + perm * 100,
                )
                for s in ("normal", "drift"):
                    obs = simulate(
                        a,
                        s,
                        SEED + 3000 + i,
                        CFG["duration_s"],
                        1.5 if k == "higher_noise" else 1.0,
                    )
                    mon = Monitor(study["thresholds"])
                    mon.run(obs, CFG["duration_s"] * 10**9)
                    for d in CFG["detectors"]:
                        out.append(
                            dict(
                                rep=i,
                                condition=k,
                                perm=perm,
                                scenario=s,
                                detector=d,
                                **score(
                                    mon.events, labels(s, CFG["duration_s"]), CFG["duration_s"], d
                                ),
                            )
                        )
    return pd.DataFrame(out)


def figures(timing, blocks, by_scenario):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update(
        {
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.edgecolor": "#d0d6de",
            "axes.labelcolor": "#384461",
            "text.color": "#1e2940",
            "axes.titleweight": "bold",
        }
    )

    def finish(fig, name):
        fig.tight_layout(pad=1.9)
        fig.savefig(RESULTS / f"{name}.png", dpi=160)
        plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    for ax, key, title in zip(
        axes, ["p99_ms", "lag1"], ["99th percentile interval (ms)", "Lag-one correlation"]
    ):
        for j, m in enumerate(CFG["models"]):
            vals = timing[timing.model == m][key]
            ax.scatter(
                np.linspace(j - 0.13, j + 0.13, len(vals)), vals, color=COLORS[0], s=20, alpha=0.68
            )
            if vals.count():
                ax.hlines(vals.mean(), j - 0.21, j + 0.21, color="#0a826e", lw=3)
            else:
                ax.text(j, 0, "N/A", ha="center")
        ax.set_xticks(range(5), NAMES.values(), rotation=24, ha="right")
        ax.set_title(title, loc="left")
        ax.grid(axis="y", alpha=0.17)
    finish(fig, "timing")
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2))
    for ax, key, title in zip(
        axes, ["fa1000", "recall"], ["False alarms per 1,000 normal parcels", "Event recall (%)"]
    ):
        for j, d in enumerate(CFG["detectors"]):
            for q, m in enumerate(CFG["models"]):
                a = blocks[(blocks.detector == d) & (blocks.model == m)][key].to_numpy()
                a = a * (100 if key == "recall" else 1)
                mean, lo, hi = interval(a)
                x = q + (j - 1.5) * 0.19
                ax.errorbar(
                    x,
                    mean,
                    yerr=[[max(0, mean - lo)], [max(0, hi - mean)]],
                    fmt="o",
                    capsize=3,
                    label=d if q == 0 else None,
                    color=COLORS[j],
                    markersize=5,
                )
        ax.set_xticks(range(5), NAMES.values(), rotation=24, ha="right")
        ax.set_title(title, loc="left")
        ax.grid(axis="y", alpha=0.17)
        ax.legend(
            frameon=False,
            ncol=4,
            loc="lower left",
            bbox_to_anchor=(-0.04, 1.09),
            columnspacing=0.8,
            handletextpad=0.2,
        )
    finish(fig, "performance")
    fig, ax = plt.subplots(figsize=(8, 3.6))
    d = blocks[blocks.detector == "D4"]
    for j, m in enumerate(CFG["models"][:-1]):
        s = (
            d[d.model == m].set_index("rep").fa1000
            - d[d.model == "reference"].set_index("rep").fa1000
        )
        ax.scatter(s, np.linspace(j - 0.18, j + 0.18, len(s)), s=30, color=COLORS[j], alpha=0.76)
        ax.scatter(s.mean(), j, s=78, marker="D", color="#20243f")
    ax.set_yticks(range(4), list(NAMES.values())[:-1])
    ax.invert_yaxis()
    ax.axvline(0, color="#8991a7", ls="--", lw=1)
    ax.set_xlabel("Difference in false alarms per 1,000 normal parcels")
    ax.set_title("Hybrid detector compared with reserved recordings", loc="left")
    finish(fig, "pairs")


def analyse(batch):
    runs = storage.runs(batch)
    n = CFG["traces_per_split"]
    required = set(itertools.product(CFG["models"], CFG["scenarios"], range(n)))
    if len(runs) != len(required) or required != {
        (r["model"], r["scenario"], r["rep"]) for r in runs
    }:
        raise ValueError("Study matrix missing or repeated conditions")
    study = storage.load(storage.folder(runs[0]) / "manifest.json")
    validate_study(study)
    results = []
    matches, history, runtimes = [], [], []
    for r in runs:
        if (
            r["status"] != "complete"
            or r["duration"] != CFG["duration_s"]
            or r["noise"] != 1.0
            or r["seed"] != SEED + 3000 + r["rep"]
        ):
            raise ValueError("Unfinished or inconsistent study")
        metadata = storage.load(storage.folder(r) / "manifest.json")
        if (
            any(metadata[k] != study[k] for k in ["thresholds", "inputs", "block", "config"])
            or metadata["config"] != CFG
        ):
            raise ValueError("Mixed calibration")
        decisions = replay(r)
        base = {key: r[key] for key in ("model", "scenario", "rep")}
        for event in decisions:
            if event["kind"] in ("warning", "resolved", "destination"):
                history.append({**base, **{k: event[k] for k in ("parcel", "t", "kind", "reason")}})
        summary = json.loads(r["summary"])
        runtimes.append({**base, "steps": summary["steps"], "runtime_s": summary["runtime_s"]})
        for d, row in summary["scores"].items():
            hits = []
            score(decisions, labels(r["scenario"], r["duration"]), r["duration"], d, hits)
            matches.extend({**base, "detector": d, **hit} for hit in hits)
            results.append(
                dict(model=r["model"], detector=d, rep=r["rep"], scenario=r["scenario"], **row)
            )
    df = pd.DataFrame(results).sort_values(["model", "detector", "rep", "scenario"])
    hits_df = pd.DataFrame(
        matches,
        columns=[
            "model",
            "scenario",
            "rep",
            "detector",
            "parcel",
            "onset_ns",
            "alert_ns",
            "delay_ms",
            "check",
        ],
    )

    def with_median(keys):
        med = hits_df.groupby(keys).delay_ms.median().rename("median_delay_ms")
        return pool(df, keys).join(med, on=keys)

    summary = with_median(["model", "detector"])
    scenarios = with_median(["model", "detector", "scenario"])
    diffs, blocks = paired(df)
    timing = timing_table(n, study["block"])
    RESULTS.mkdir(parents=True, exist_ok=True)
    for name, a in [
        ("evaluations", df),
        ("matches", hits_df),
        ("confirmation_history", pd.DataFrame(history)),
        ("runtime", pd.DataFrame(runtimes)),
        ("summary", summary),
        ("scenarios", scenarios),
        ("paired", diffs),
        ("by_repeat", blocks),
        ("timing", timing),
        ("sensitivity", sensitivity(study)),
    ]:
        a.to_csv(RESULTS / f"{name}.csv", index=False, float_format="%.10g")
    storage.write(
        RESULTS / "study.json", {k: study[k] for k in ["block", "thresholds", "inputs", "config"]}
    )
    figures(timing, blocks, scenarios)
    print(summary[summary.model == "reference"].to_string(index=False))
    print(diffs[(diffs.detector == "D4") & (diffs.metric == "fa1000")].to_string(index=False))
