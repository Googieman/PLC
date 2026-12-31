# PLC simulator

Open [Simulator](http://127.0.0.1:8765/#simulator). Refresh once if you had ChronoPLC open before the update. This is an isolated, scan-driven virtual PLC. It never sends your project to LinuxCNC, a physical PLC or a network device. The **PLC lab** tab still replays the earlier fixed ClassicLadder capture.

![Starter circuit while Gate A is energized](simulator.png)

## Try the sorter

1. Choose **Load sorter** if you have a different circuit open. Click **Run**. Choose **0.25×** to follow each parcel. Active pins and cables turn green.
2. Click the wire from **Enable** to **I0**. The probe shows the source and input for the last 160 scans. **Interrupt signal** leaves the switch on and pulls the input low. The belt stops. **Restore signal** resumes movement. A broken wire with a low source produces no discrepancy until energized.
3. Click **Reverse route bit** and wait for the next parcel to reach the gates. Watch the target, selected gate and wrong-delivery count. Clear the fault. A parcel that has already crossed the junction keeps its route.
4. Try **Freeze heartbeat** and **Jam conveyor** together. Open **Events** to see the runtime and process alarms and their correlation. Clear all to recover. **Export log** saves the design, state, sampled wire histories and up to 300 recent events.
5. **Pause** freezes automatic scanning. **Step** advances exactly one scan. **Reset** clears the runtime and fault state while preserving wiring and applied programs. Switching dashboard tabs keeps the worker alive. Closing or refreshing the browser ends this interactive run.

## Wire a new circuit

Select **Blank** and confirm. Choose **Add module** and add a Switch, PLC and Lamp. Drag their title bars to position them. Click a square output pin and then a round input pin. The reverse click order also works.

| Source | Destination |
|---|---|
| Switch OUT | PLC I0 |
| PLC Q0 | Lamp IN |

A new PLC starts with `Q0 = I0`. Click **Run**, then toggle the switch. The lamp follows the PLC. To remove a cable, select it or use **Connection list → Disconnect**. Select a module header to remove the module. Click the zoom percentage to fit the canvas width. The circuit supports up to 24 modules and 96 wires with one driver per input and multiple destinations per output. Unconnected inputs are low. A relay supplies normally open and normally closed outputs. Clock supplies a 1 Hz square wave.

## Write your own program

Select **Edit rungs** on the PLC. In the diagram, choose a contact address from its dropdown. Click the contact symbol to invert it. Use **+** for a series contact and **Parallel** for an alternative branch. Change the coil dropdown, move rungs with the arrows, or add a rung. Green indicates a conducting path. **Apply program** commits the draft, resets the run and clears memory.

For the switch and lamp circuit choose **Text** and try this program.

```text
T0(500) = I0
Q0 = T0
```

With the switch on, the lamp lights after 500 ms of accumulated true scans. Turning the switch off resets the on-delay timer. For latch behaviour, add a second switch on I1. Set its initial state to OFF. Use the following program.

```text
M0 = !I1 & I0 | !I1 & M0
Q0 = M0
```

I0 starts the latch and I1 clears it. Inputs I0–I7, outputs Q0–Q7, memory M0–M7, timers T0–T3 and constants 0 and 1 are available. Use one assignment per line. `!` inverts a contact, `&` joins contacts in series, and `|` joins parallel branches. Series binds before parallel. Each coil may be written once. Each timer needs an integer preset of 1–60000 ms. Each rung allows six branches of eight contacts. No scripts, calls, loops or external instructions are accepted.

## Scan order and feedback

The virtual PLC starts with memory and outputs low. Each scan samples switches, clocks and plant sensors, latches the inputs for every controller and relay, executes programs from top to bottom, then commits the outputs to the motor, gates and lamps. Later rungs can read earlier coils in the same PLC. Links between PLCs sample the preceding output image. This makes feedback deterministic. The wire probe records values at the receiving module's sample time.

One shared conveyor has a sensor module and a drive module. The starter maps I0 to enable, I1 to parcel present, I2 to destination B and I3/I4 to the two bin readings. Q0 drives the belt, Q1 and Q2 select the gates and Q3 lights a confirmation lamp. The belt moves at 1 mm per simulated millisecond while driven. Presence covers 550–800 mm. The model waits at the 800 mm junction until exactly one gate is active. Feedback starts at 960 mm. A new parcel enters at 1,200 mm. The route sequence repeats A, B, B, A. The conveyor stays idle when no motor wire is energized.

Choose **Fixed 10 ms** or **Measured intervals**. The latter cycles through the 1,187 intervals in `recordings/sorter.csv`, bundled at build time. Neither choice measures browser wall-clock latency. The worker limits catch-up after suspension. The UI can display fewer frames than the number of scans.

## Faults and limits

Invert first rung changes the first rung result before its coil or timer. Flip Q1 output changes the signal after logic evaluation. Freeze heartbeat holds the diagnostic count while scanning continues. Scan overrun substitutes 32 ms per scan. The lab checks a 12 ms deadline and 25 ms watchdog. Photoeye blocking, route reversal, bin feedback swaps and belt jams change the corresponding virtual signals or movement. Controller-specific faults target the selected PLC. Each fault type can be active on one controller at a time. A cable interruption affects only that connection. Faults persist until cleared or reset.

The indicators are diagnostic checks in a simulator with known internal state. Correlation groups recent layers within 250 simulated ms. The lab does not establish malicious intent or validate an industrial controller. The interpreter implements the subset above. It cannot import vendor programs or deploy code to a PLC.

## Save, reopen and verify

Applied projects are saved locally in the browser. **Save** downloads a reusable JSON design. **Open** loads a design after validation. Editing connections or logic starts a new run. Moving a module only changes its position. Undo and redo cover up to 40 design edits. Runtime switch values, faults, clock and event history are separate from the saved design.

Two ready-to-open files are in `examples/circuits/`. To run the engine tests use `cd web && npm test` on the tested Node 26 setup. With the dashboard running, run `.venv/bin/python scripts/check-simulator.py` from the project root. It uses a temporary Chromium profile.
