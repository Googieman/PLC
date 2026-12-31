"""Keep headline results in sync with the published counts."""

import csv

from chronoplc import ROOT


def test_paper_counts():
    with (ROOT / "results/evaluations.csv").open() as file:
        records = list(csv.DictReader(file))
    assert (
        len(records)
        == len({tuple(r[k] for k in ("model", "rep", "scenario", "detector")) for r in records})
        == 1000
    )
    report = (ROOT / "docs/REPORT.md").read_text()
    for detector in ("D1", "D2", "D3", "D4"):
        subset = [r for r in records if r["detector"] == detector and r["model"] == "reference"]

        def count(key, rows=subset):
            return sum(int(r[key]) for r in rows)

        tp, n, total = count("detected"), count("incidents"), count("alerts")
        assert count("clean") == 2500 and n == 450
        assert (
            f"| {detector} | {tp} | {n - tp} | {count('false') / 2.5:.1f} | {tp / n:.1%} | {tp / total:.1%} | {2 * tp / (total + n):.3f} |"
            in report
        )
