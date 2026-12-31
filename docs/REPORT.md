# Does PLC timing change the apparent reliability of an intrusion detector?

> ChronoPLC  /  A software PLC and a simulated conveyor

With measured timing, the hybrid detector found 372 of 450 synthetic incidents and raised 27.6 false alarms per 1,000 clean parcel observations. Fixed timing raised the estimated rate by 7.2, with a 95% paired bootstrap interval from −10.0 to +23.6. The direction remains uncertain. The hybrid caught more drift than a timing rule alone, at a cost in false alarms.

![The replay dashboard shows the simulated belt, the observed scan intervals and the decisions available at the selected instant.](dashboard.png)

## What the experiment can establish

A real LinuxCNC process supplied scheduling intervals. The conveyor, reports, incidents and independent bin readings were simulated. An alert establishes inconsistency with a model or another observation. This design cannot determine intent, identify an attacker or certify performance on physical machinery.

---

# The security question

A conveyor moving at one metre per second normally travels 10 mm in a 10 ms scan. If the next scan arrives after 14 ms, a valid reading may show 14 mm of movement. A monitor that always expects 10 mm sees a 4 mm error. A monitor with a trustworthy timestamp can account for that extra distance. Whether this matters in practice depends on the actual variability, the sensor noise and the alert threshold.

## What earlier studies establish

[Scanning the Cycle](https://doi.org/10.1145/3433210.3453102) studies how to infer PLC scan timing from communications for authentication. A [comparison of virtual PLC runtimes](https://publikationen.bibliothek.kit.edu/en/1000186558) evaluates scheduling precision, jitter and deadline violations across container and runtime configurations. Both motivate measuring the execution environment when evaluating a security claim.

[Research on sampling jitter](https://doi.org/10.1016/j.cherd.2011.06.007) examines the effect of varying sample periods on linear control performance. [Work on invariant rules for industrial control systems](https://www.sciencedirect.com/science/article/pii/S096706612400323X) already incorporates temporal dependencies between process variables. [A Statistical Analysis Framework for ICS Process Datasets](https://research.unipd.it/retrieve/4da59665-5e8b-4fc9-81dc-f075bcf51b71/cispa_all_3279.pdf) highlights the importance of normal sensor distributions when assessing anomaly detectors.

## Proposed contribution

This project measures the error in an IDS evaluation that arises when a researcher substitutes a simpler clock. It holds the parcel schedule, noise process, incident windows and detector calibration constant. Each timing model is assessed against an independently recorded schedule. Four versions of the same monitor separate the effects of elapsed time and a rolling statistic.

The reusable contribution is the paired benchmark, including the ordered timing measurements, label-separated replay and evidence for each decision. The literature comparison motivates this scope. It does not establish a first-in-the-world claim.

## Threat assumptions

The monitor trusts timestamps, object identity, belt speed and a separate bin sensor. Position and sorter reports may be inaccurate. A communication delay may withhold evidence without changing a report. Physical faults, manipulated data and modelling errors can lead to the same warning or alert. Simultaneous corruption of the trusted sources is outside the experiment.

> Primary question  /  Does a fixed 10 ms assumption understate hybrid false alarms relative to the reserved timing records?

---

# Measurement and experimental design

## What was measured

LinuxCNC 2.9.4 ran in POSIX simulation mode on a shared x86-64 laptop with an Intel Core i5-12450H, Linux 7.3.10-6-omarchy and the powersave governor. Other work on the host was not isolated. A [timing probe](https://www.linuxcnc.org/docs/html/man/man9/timedelta.9.html) ran immediately before [ClassicLadder](https://linuxcnc.org/docs/stable/html/man/man9/classicladder.9.html) on a nominal 10 ms thread. The ladder incremented a counter once per update. A [sampler](https://www.linuxcnc.org/docs/stable/html/man/man1/halsampler.1.html) recorded the interval and counter together. These intervals measure probe spacing. They do not measure the time spent executing ladder instructions.

The recorder discarded the initial observation, checked every subsequent sequence number against the counter and required zero overruns. A deliberately removed row failed the validation check. There was no longer warm-up exclusion, so startup transients can contribute to the tails.

The six short pilot runs showed peak intervals of 10.265 ms without sampling and 10.282 ms with sampling. In a separate six-run check after the study, mean wall time per update was 10.0074 ms without recording and 10.0067 ms with recording. The largest intervals were 10.292 and 10.317 ms respectively. Timing the counter reads introduces uncertainty. Three runs per mode cannot resolve such small cost differences.

## Split before evaluation

The analysis retained 30 complete recordings of 6,000 intervals each. Ten sessions supplied the timing models, ten calibrated the detectors and ten served as the final reference. These roles alternated during collection. A recording used in software development was reclassified as a pilot and replaced at the end. No capture failure was logged. All 180,000 retained intervals passed the sequence and counter checks.

## Schedules and repetitions

The four alternatives were a fixed 10 ms period, independent draws from the fitting pool, an intact fitting session and a moving-block bootstrap of fitting sessions. The fitting rule selected 64 scans per block. The reference used one untouched test session at each index. Timing validation used all 6,000 intervals per schedule.

The [SimPy clock](https://simpy.readthedocs.io/en/stable/topical_guides/time_and_scheduling.html) advanced in integer nanoseconds. Each run used a common 59 s horizon, providing a margin for differences in total schedule length. Each repeat shared a parcel schedule and time-indexed noise across conditions. This yielded 5 schedules × 5 scenarios × 10 repeats, or 250 observation streams. Four detectors read each stream.

> The study groups 1,000 detector evaluations into ten paired repeats.

---

# How an observation becomes an alert

One parcel enters each second. At 1,000 mm/s it reaches the sorter after 800 ms. Position noise has a standard deviation of 0.08 mm on a shared millisecond grid. Each scan observes the current position before sorting. A separate bin event follows the sort report after 30 ms under ordinary conditions.

## Motion checks

The instantaneous error is the absolute difference between reported displacement and speed times the assumed interval. The rolling score averages this error over the last 100 ms after a full window of history. History resets for each parcel. A detector records its first motion alert on that parcel, including both reasons if they coincide.

| Detector | Interval | Rule (mm) | Rolling (mm) | Calibration alarms |
|---|---|---|---|---|
| D1 · Baseline | Nominal | 0.609 | — | 5 / 590 |
| D2 · Timing rule | Elapsed | 0.424 | — | 5 / 590 |
| D3 · Baseline + statistic | Nominal | 0.611 | 0.283 | 5 / 590 |
| D4 · Hybrid | Elapsed | 0.424 | 0.197 | 5 / 590 |

Each detector has the same nominal 1% calibration budget. The threshold procedure uses clean parcel maxima and combines the two normalized features for D3 and D4. All cutoffs remain fixed across schedules and scenarios. The protocol gives the exact quantiles.

## Independent destination check

At 80 ms without confirmation the monitor appends a warning. A late match resolves it. A contradictory reading triggers an integrity alert when the evidence arrives. An absent reading leaves the warning open. These checks use the original sensor timestamps, so scheduling can delay display without changing the recorded source time.

## Five paired scenarios

Normal and delayed-confirmation runs contain no labelled incidents. Three more runs introduce a triangular position error peaking at 2.125 mm, a stale position value or a contradictory sorter report. The affected parcels are 1, 5, 9 and every fourth parcel thereafter. A separate scorer matches the correct parcel and type within 300–560 ms for motion and 800–990 ms for destination.

For each schedule and detector the study counts 2,500 clean parcel observations and 450 labelled incidents. The false alarm rate counts each affected clean parcel once. Any unmatched integrity alert reduces precision. A miss remains a miss when an earlier unrelated alert suppresses detection. Warnings stay separate.

---

# Reproducing the timing of a scan

The average reference median was 10.001 ms. The largest single interval among the ten test sessions was 10.556 ms. Only 0.495% of reference intervals exceeded 10.25 ms, and none of those late intervals occurred in consecutive pairs. A description based only on the average would conceal the dependence between adjacent intervals.

![Each point represents one schedule. Horizontal marks show the means. Correlation is undefined for a constant schedule.](../results/timing.png)

| Schedule | Median (ms) | P99 (ms) | Lag-one r | Late (%) | Distance (μs) |
|---|---|---|---|---|---|
| Fixed | 10.000 | 10.000 | — | 0.000 | 69.0 |
| Independent | 10.001 | 10.237 | −0.003 | 0.538 | 10.8 |
| Recorded order | 10.001 | 10.236 | −0.398 | 0.512 | 12.4 |
| Correlated blocks | 10.001 | 10.237 | −0.387 | 0.510 | 11.0 |
| Measured reference | 10.001 | 10.233 | −0.407 | 0.495 | 0.0 |

Table entries are averages of ten schedule-level statistics. Distance is the one-dimensional Wasserstein distance to the paired test distribution. This measure ignores temporal order.

## Why the order matters

An unusually long interval on this host tended to be followed by a shorter one. Independent sampling reproduced the upper percentile closely but removed that dependence. Both ordered methods retained most of it. Only independent sampling generated a pair of consecutive late scans. These observations give a reason to test IDS performance directly before declaring a timing model adequate.

---

# Detection on reserved recordings

> Adding a rolling statistic to the elapsed-time rule found 29 additional incidents and flagged 23 additional clean parcels.

| Detector | Detected / 450 | Missed | False / 1,000 | Recall | Precision | F1 |
|---|---|---|---|---|---|---|
| D1 | 309 | 141 | 4.8 | 68.7% | 95.4% | 0.798 |
| D2 | 343 | 107 | 18.4 | 76.2% | 86.8% | 0.812 |
| D3 | 308 | 142 | 6.8 | 68.4% | 93.9% | 0.792 |
| D4 | 372 | 78 | 27.6 | 82.7% | 82.5% | 0.826 |

![Points show mean performance across ten paired repeats. Bars show exploratory 95% bootstrap intervals.](../results/performance.png)

## Which incidents did the hybrid catch?

D4 detected all 150 contradictory destinations, 149 of 150 stale reports and 73 of 150 drift events. Their respective median delays were 30.0, 10.1 and 110.2 ms. The pooled median was 30 ms. A single pooled delay conceals how long it took to detect subtle drift. D2 detected only 44 of the 150 drift events.

D4 generated 451 integrity alerts. Of these, 301 concerned motion and 150 concerned destinations. The 79 unmatched alerts included 69 on clean parcels. All 150 warnings in the delayed-confirmation condition resolved. None of those warnings counted as an integrity alert.

The statistical feature improved recall with elapsed time. Adding it to the nominal baseline alone produced one fewer match. A common calibration budget did not produce equal false alarm rates on held-out data.

---

# How much did the clock change the result?

The primary comparison was fixed timing minus the measured reference for D4. The fixed schedule gave 34.8 false alarms per 1,000 clean parcels, compared with 27.6 on the reference. In ten paired comparisons, fixed timing produced a higher rate five times, a lower rate three times and an equal rate twice.

![The colored points are paired differences. A dark diamond marks the mean. Negative values indicate fewer apparent false alarms than the reference.](../results/pairs.png)

| Timing model | False / 1,000 | Difference | 95% interval | D4 recall |
|---|---|---|---|---|
| Fixed | 34.8 | +7.2 | −10.0 to +23.6 | 84.2% |
| Independent | 17.2 | −10.4 | −22.4 to +1.2 | 83.1% |
| Recorded order | 14.4 | −13.2 | −22.8 to −5.2 | 82.9% |
| Correlated blocks | 18.8 | −8.8 | −23.6 to +5.6 | 82.2% |

We resampled ten whole paired repeats 5,000 times. The percentile interval for fixed timing spans both signs. These data do not establish that a fixed period systematically understates alarms, or that fixed and measured schedules are equivalent. Replaying an earlier fitting session gave a lower rate in this sample. Its interval excludes zero, but this is one of several secondary comparisons.

## Detector selection can change

On fixed timing D2 had a slightly higher F1 than D4, 0.828 versus 0.821. On measured timing D4 had a slightly higher F1, 0.826 versus 0.812. The observed ordering reversed. The small margins and shared input data make this an illustration of model sensitivity. A reliable ranking would require more data.

---

# Sensitivity, limits and reproduction

## Changing noise had the larger effect

For normal sorting alone, D4 flagged 30.5 parcels per 1,000 using reference timing. Raising position noise from 0.08 to 0.12 mm with the same thresholds raised that rate to 791.5 per 1,000. Drift recall rose from 48.7% to 60.7% in this stress test. That increase is poor evidence of useful detection because the monitor also fired on most normal parcels.

In a separate order check, D4 generated 15.3 false alarms per 1,000 normal parcels using intact fitting traces and 20.0 after shuffling the same values. Drift recall was 48.7% and 48.0%, respectively. We averaged five permutations within each of the ten repeats. Shuffling changes the times at which the process is sampled, even with the same underlying noise grid.

## What remains uncertain

The test used one laptop, a lightweight ladder counter, a fixed belt speed and a repeating parcel schedule. The detector knows the speed and trusts its clock. Bin events are timestamped independently, so their delay is largely fixed by design. Consecutive runs on a shared host can have common load patterns. The confidence intervals condition on this calibration and fitting pool and do not cover every source of uncertainty.

The 250 simulations consumed 6.37 seconds of summed worker processing through scoring, excluding timing acquisition, final writes, replay audits and analysis. The verification procedure regenerated observations from saved intervals, reran every decision and compared labels and scores. A fresh installation reproduced all 1,000 evaluations and scientific summary tables.

## How to reproduce the comparison

Run `scripts/setup.sh` followed by `.venv/bin/python scripts/reproduce.py --full`. Inspect `results/paired.csv` for D4 and the fa1000 metric. The ten component pairs are in `results/by_repeat.csv`. The data dictionary and detailed methods are in `docs/PROTOCOL.md`. Parcel 4 in `examples/demo` demonstrates a warning followed by a contradiction.

## Conclusion

Measured timing exposed a trade-off between drift detection and false alarms. Matching the timing distribution alone missed serial dependence. Preserving that dependence did not guarantee a closer estimate of hybrid false alarms. The next study should vary workload and host, test calibration under changing sensor noise, and measure the additional delays in a closed-loop controller and plant.

---

# Appendix · Interactive PLC integrity lab

> A separate validation exercise using a two-output ClassicLadder sorter

The original timing study used a counter workload. This extension ran an additional ladder program with two simulated digital inputs, two output coils and a heartbeat. Twelve parcel cycles produced 1,187 retained scans. All four input combinations occurred. Each output matched the expected route throughout this clean recording. This is one functional check with software-generated inputs.

![The lab shows two simultaneous synthetic faults on the recorded sorter. The input and output values are displayed at the selected scan.](lab.png)

The logic monitor compares a local program snapshot with its approved hash. The execution monitor checks the coil truth table and route stability while a parcel is present. The runtime monitor checks the heartbeat, a 12 ms deadline and a simulated 25 ms watchdog. A fourth module groups findings across layers within 250 ms.

The thresholds are illustrative design choices. The bin reading is derived from the output coils in this lab and is not independent evidence. The simulated changes affect replay data only. The file comparison cannot prove what a deployed controller is executing. Correlation cannot establish a cause. No lab overlays enter the original performance estimates.

---

# Appendix · Closed-loop virtual PLC

The editable simulator executes a bounded ladder language in a browser worker. Users can connect modules, apply a controller program and inspect how the resulting outputs affect the conveyor and subsequent inputs. It supports contacts in series and parallel, memory coils and on-delay timers. All connections and fault controls are virtual.

![In the starter circuit an enable switch and four sensor signals feed a virtual PLC. Its outputs operate the motor, two gates and an indicator lamp.](simulator.png)

## What the extension tests

In the starter project, interrupting the enable cable causes a high source and a low PLC input. The motor stops. Repairing the connection permits movement on the next scan. Changing the routing program can send a parcel to the wrong bin. These checks test the simulator's signal paths and control semantics.

The virtual clock uses a fixed 10 ms period or loops over the separate 1,187 measured sorter intervals. Browser scheduling affects display speed. The interpreter and conveyor model are software abstractions. The virtual faults are functional demonstrations, and none of these runs contribute to the 1,000 evaluations reported in the study.
