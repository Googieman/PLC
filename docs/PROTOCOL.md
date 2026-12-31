# ChronoPLC study protocol and data dictionary

## Research question

Does replacing measured SoftPLC scheduling with simplified timing change the estimated false alarm rate of a hybrid integrity monitor? The primary comparison is D4 under fixed timing minus D4 under reserved recordings, in false alarms per 1,000 normal parcel observations. We predicted fixed timing might understate alarms. Differences in either direction count. Secondary questions concern the effect of elapsed time, the rolling statistic, sequence order, noise and alert latency.

The design is a paired simulation study. No field network traffic, hardware control or external targets are involved. We trust time, parcel IDs, the configured motion model and the independent virtual bin sensor. Position and sorter reports can disagree with the process. Faults and compromised telemetry may look identical to this monitor. Missing evidence is a separate state.

## Timing acquisition and splits

`plc/scan.hal` schedules the functions in order on a nominal 10 ms POSIX thread. Each invocation of `timedelta.0` estimates the interval since the previous invocation. The ladder refresh increments an independent signed integer output once. The sampler stores the interval and counter in a 2,048-entry buffer. `halsampler -t` adds a sequence number. Exclude record 0 with counter 1 because it lacks a preceding interval. There is no additional steady-state warm-up removal.

The acceptance rule requires 6,000 positive intervals with consecutive sequence 1 through 6,000, a counter equal to sequence plus one, no buffer overrun and successful process termination. A gap invalidates the attempt. Save partial attempts separately. The validated raw file uses `seq,dt_ns,ladder_count`. Cumulative interval sums define relative nanoseconds. The final simulation step is clipped at the common 59 s horizon. The timing comparison uses all 6,000 intervals. The shorter simulation horizon gives generated schedules room to vary.

Each split contains 10 separately started timing sessions. Cycle through fitting, calibration and testing in that order. One original test recording used during software development was moved to `pilot/development.csv` and replaced after the interleaved series. The replacement is the final test-00. `sessions.csv` has no header. Its fields are relative file, start and end in local ISO time. `host.json` describes the common environment. The synthetic gap fixture, development trace and pilot measurements never enter the study.

| Schedule | Generation | Allowed source |
|---|---|---|
| Fixed | Constant 10,000,000 ns | Configured period |
| Independent | Sample intervals uniformly with replacement | All fitting intervals |
| Recorded order | Replay the fitting sequence at the paired index | One fit session |
| Correlated blocks | Sample a session uniformly, then a valid contiguous start, concatenate blocks and truncate | Fit sessions only |
| Measured reference | Replay in order without parameter fitting | One reserved test session |

For block size, find the first lag k from 1 to 31 where the median across fit sessions of the absolute autocorrelation is below 0.05 at k, k+1 and k+2. Use max(4, 2k), or 64 when no such k exists. Record the chosen length in `results/study.json`. A constant sequence has undefined correlation. An interval above 10.25 ms is late. Count contiguous late runs and adjacent late pairs. The Wasserstein distance compares interval distributions in microseconds, independent of order.

## Twin, events and pairing

One parcel enters each second. Speed is 1,000 mm/s. Until age 800 ms, the monitor receives position at scan boundaries. A sorter reports at age 800 ms. An independent simulated sensor confirms the true bin after 30 ms unless delayed. Destination repeats A, B, B, A. Source events keep their original timestamps even when the engine drains them at the next scan. A timestamp tie processes sensor events before the scan. A confirmation exactly on the deadline is on time.

Use master seed 241226. For zero-based repeat j, the noise seed is master + 3000 + j, clean calibration uses master + 4000 + j, and random timing uses master + 8000 + j. Draw Gaussian position noise of standard deviation 0.08 mm on a 1 ms grid and index it by simulated time. This shares the underlying noise process across scenarios and models without using scan count as a clock.

| Scenario | Change for parcels 1, 5, 9, …, 57 | Scoring window in parcel age |
|---|---|---|
| Normal | None | None |
| Delay | Confirmation after 135 ms | Benign, warning expected |
| Drift | Triangular position offset from 300 to 550 ms with peak 2.125 mm | Motion, 300–560 ms |
| Stale | Hold nominal position at 300 mm from 300 to just before 550 ms, with sensor noise | Motion, 300–560 ms |
| Conflict | Sorter reports the opposite of the independent bin | Destination, 800–990 ms |

The mixed demonstration also includes permanent missing readings and delayed contradictions. Exclude this demonstration and live sessions from the benchmark. The scorer owns incident labels. The monitor only consumes `(t, parcel, op, value, bin)`.

## Detector definitions and calibration

| Detector | Expected displacement | Checks |
|---|---|---|
| D1 | Speed × nominal interval | Instantaneous rule |
| D2 | Speed × elapsed interval | Instantaneous rule |
| D3 | Speed × nominal interval | Rule or rolling statistic |
| D4 | Speed × elapsed interval | Rule or rolling statistic |

Compute absolute error between the reported displacement and expected displacement. The statistic is the arithmetic mean of these errors over the trailing 100 ms, excluding the left endpoint. Require at least 100 ms of observed history. Clear history on a new parcel. Invalid timing aborts the run. Record the first excursion per detector and parcel, including both reasons if simultaneous. Later excursions cannot replace an early alert. Consequently an early false trigger can suppress a genuine match later in the same parcel.

Calibrate separately for each variant using the same 590 clean parcels. Take the maximum of each active feature per parcel. Normalize each feature by its 97th percentile over those maxima. Take the largest normalized feature per parcel and set the common multiplier to its 99th percentile using the higher order statistic. Restore units by multiplying by the feature scales. Strictly greater values trigger. The nominal 1% calibration budget is approximate in a finite sample. Freeze all thresholds before evaluating any timing model.

For every detector, compare sort and bin by parcel. At age 880 ms without evidence, append a warning. Append a resolution for a late match or an integrity alert for a contradiction. Keep warnings open indefinitely within that run if no confirmation arrives. Warnings never count as intrusion alerts. The same bin decisions are shared by all four variants.

## Scoring and uncertainty

Match the first alert of the correct type on the labelled parcel inside its inclusive time window. At most one match is allowed per label. All other alerts are unmatched. The primary rate counts unique affected clean parcels per 1,000 clean parcels. An unmatched alert on a labelled parcel affects precision but cannot enter the clean denominator. Recall equals matched incidents divided by all incidents. Precision equals matches divided by all integrity alerts. F1 equals twice the matches divided by the sum of alerts and incidents. Unavailable ratios and delays are blank.

There are 59 parcels per run. Per detector and schedule there are 2,950 parcel observations across all scenarios and repeats, including 450 labelled incidents and 2,500 clean observations. Repeated scenarios deliberately reuse clean portions. Pool counts for proportions. For matched incidents, subtract the label onset from the source timestamp of the alert. `median_delay_ms` pools individual delays. `mean_median_delay_ms` averages available run medians, as shown on the dashboard. A delay conditioned on detection cannot describe the missed cases.

Within each repeat, pool the five scenarios and subtract the corresponding reference value from each model. Resample the ten paired differences with replacement 5,000 times using the master seed and report the 2.5th and 97.5th percentiles of the means. A paired delay uses the mean of available run medians. Inspect the raw paired points. The intervals are exploratory and conditional on this fit and calibration. Shared host and shared training inputs limit independence. No scan-level inference or claim of equivalence is justified.

Two sensitivity analyses use normal and drift only. Shuffle each complete fitting trace five ways, keeping exactly its interval multiset. Use master + j + 100 × permutation index. Average the shuffles within each repeat. Also increase the reference noise scale by 50% without changing thresholds. These comparisons are secondary.

## Evidence files

Each completed `runs/<run-id>/<attempt>/` contains a manifest with configuration, input SHA-256 digests, thresholds, seeds and trace identity. The run object captures the state at start. The SQLite index is authoritative for final status. `timing.parquet` stores sequence and interval ns. `observations.parquet` has run metadata and one-based seq, t in ns, parcel, op, value in mm for position, and bin for sort and bin events. Ignore non-applicable zero or empty values. `events.json` records detector, time, reason and one-based source observation. Warning links point to the sort that started the timer. `labels.json` holds scoring windows. `summary.json` stores counts, timing summaries and simulation processing seconds. `stream.jsonl` holds incremental live updates.

| Published file in `results/` | Meaning |
|---|---|
| `study.json` | Frozen settings and recording hashes |
| `timing.csv` | Distribution, lag and burst statistics by repeat and schedule |
| `evaluations.csv` | All 1,000 detector evaluations |
| `summary.csv` and `scenarios.csv` | Pooled counts, rates and delays |
| `by_repeat.csv` and `paired.csv` | Raw repeat metrics and model minus reference intervals |
| `matches.csv` | Matched parcel, label onset, alert time, delay and reason |
| `confirmation_history.csv` | Warnings, resolutions and contradictions, once per stream |
| `sensitivity.csv` | Ordered, shuffled, reference and increased noise checks |
| `runtime.csv` | Measured worker time per simulation through scoring, excluding final file writes and verification |

The evaluation batch is accepted only if it contains every model, scenario and repeat exactly once under the same calibration, duration, noise setting and seed convention. The worker and analysis replay observations before trusting scores. Attempts marked invalid or interrupted stay outside exported scores.
