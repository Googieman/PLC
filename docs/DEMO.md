# Demonstrating ChronoPLC

Allow about five minutes. Open [Monitor](http://127.0.0.1:8765/), select **Mixed demonstration** with **Measured reference** and use **Hybrid IDS**. The initial replay opens partway through the run so that several decisions are visible. The timestamps below are elapsed seconds.

## 1 · Define the boundary

The real measurement is the spacing between invocations on the ClassicLadder thread. The belt, reports, physical movement and bin sensor are simulated. One parcel enters each second. The monitor knows the nominal speed, measured timestamps and observed reports. The separate scorer knows the labels.

## 2 · Follow two different outcomes

Click an event in the log to jump to that point. Use **Restart**, **Next event**, the timeline and the speed selector to see how the evidence changes. The colored marks show navigation targets for the full recording. The counts and decisions reflect the selected instant.

| Parcel | Time | What to point out |
|---|---|---|
| 4 | 3.800 | Sorter reports B. The independent sensor is pending. |
| 4 | 3.880 | The 80 ms deadline expires. There is a warning and no destination alert yet. |
| 4 | 3.935 | The bin sensor reports A. The monitor appends a mismatch. Rewind to see the earlier pending state. |
| 6 | 5.880 | The sensor never confirms. This warning stays open, even after other parcels arrive. |
| 8 | 7.880 | The bin confirmation is late. |
| 8 | 7.935 | The delayed A reading agrees. The earlier warning remains in the history and a resolution appears. |
| 12 | 11.935 | A later parcel contradicts the reported destination. Contrast this with parcel 8. |

Click a motion alert on parcel 5. Compare the reported displacement with speed × elapsed time. The details show the threshold and observation number. Switch between D1 and D4 at the same instant. Both detectors receive identical observations. The shared destination check is unchanged.

For a direct file audit, open `examples/demo/events.json`, find a decision and use its one-based `observation_seq` in `observations.parquet`. This command prints the warning and contradiction on parcel 4 and their source rows.

```bash
.venv/bin/python - <<'PY'
import json
from pathlib import Path
import pyarrow.parquet as pq
p = Path("examples/demo")
rows = pq.read_table(p / "observations.parquet").to_pylist()
for event in json.loads((p / "events.json").read_text()):
    if event["parcel"] == 4 and event["detector"] == "all":
        print(event["t"], event["kind"], rows[event["observation_seq"] - 1])
PY
```

## 3 · Inspect the research comparison

Open **Research** and choose the batch with 50 runs per timing schedule across all scenarios. Compare the fixed and measured reference bars. Change the detector, then choose **Position drift**. Compare missed incidents and motion alerts. Choose **Bin conflict** to show the independent check. The delay shown in this view is the mean of run medians among detected cases. The paper also reports pooled medians. Export includes all complete runs, so retain the study batch ID when filtering.

## 4 · Show that the worker owns time

With the simulation host idle, choose **New experiment → Live capture → Mixed demonstration → 30 seconds**. Start capture. Close the tab after the first events and reopen the dashboard before completion. The stream resumes from recorded history. After completion, use **Experiments → Open** for replay. If LinuxCNC is unavailable, demonstrate the same independent worker with a recorded batch. A replay has recorded timestamps and cannot demonstrate live scheduling.

## 5 · State the limit

These trials evaluate an integrity monitor against controlled synthetic disagreements on one host. A false report might result from a fault or tampering. No claim about a particular real attack, physical safety or hardware PLC timing follows from this study.
