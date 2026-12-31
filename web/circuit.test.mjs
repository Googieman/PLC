import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  Engine,
  parse,
  format,
  validate,
  starter,
  unit,
} from "./src/circuit.ts";
const trace = readFileSync(
  new URL("../recordings/sorter.csv", import.meta.url),
  "utf8",
)
  .trim()
  .split("\n")
  .slice(1)
  .map((r) => Number(r.split(",")[1]) / 1e6);
const advance = (e, n) => {
  for (let i = 0; i < n; i++) e.step();
  return e.state;
};
const sample = () => new Engine({ ...starter(), timing: "fixed" }, trace);
test("Starter circuit closes its feedback loop on fixed and measured scans", () => {
  for (const e of [sample(), new Engine(starter(), trace)]) {
    const s = advance(e, 102);
    assert.equal(s.ports["u5.IN"], true);
    assert.equal(s.actual, "A");
    advance(e, 120);
    assert.equal(s.actual, "B");
    assert.equal(s.ports["u3.I4"], true);
    advance(e, 1200);
    assert.equal(s.delivered, 11);
    assert.equal(s.wrong, 0);
    assert.deepEqual(s.warnings, []);
    assert.ok(s.events.every((x) => x.layer === "Sorter"));
  }
});
test("Removing motor cable stops motion and changing program reverses sorting", () => {
  const p = starter();
  p.wires = p.wires.filter((w) => w.to !== "u4.Motor");
  assert.equal(advance(new Engine(p, trace), 300).position, 0);
  const b = starter();
  b.units[2].code = "Q0=1\nQ1=I1&I2\nQ2=I1&!I2";
  assert.equal(advance(new Engine(b, trace), 250).wrong, 2);
});
test("One driver per input and bounded valid files only", () => {
  for (const patch of [
    { from: "u1.OUT", to: "u3.I0" },
    { from: "u3.I7", to: "u3.I6" },
    { from: "u1.OUT", to: "u7.IN" },
  ]) {
    const p = starter();
    p.wires.push(patch);
    assert.throws(() => validate(p));
  }
  for (const id of ["__proto__", "constructor", "u0", "u3"]) {
    const p = starter();
    p.units[0].id = id;
    assert.throws(() => validate(p));
  }
  const p = starter();
  p.wires.push({ from: "u1.OUT", to: "u3.I7" });
  validate(p);
});
test("Bounded ladder grammar rejects invalid addresses, duplicate coils and code", () => {
  for (const s of [
    "Q0=I9",
    "Q0=I0\nQ0=1",
    "Q0=I1||I2",
    "T0=1",
    "T0(65000)=1",
    "I0=Q1",
    "Q0=!!I1",
    "Q1=alert(1)",
    "Q1=I1&",
    "Q1=" + "I1&".repeat(8) + "1",
  ])
    assert.throws(() => parse(s));
  assert.deepEqual(
    parse(format(parse("q0 = i1 & !i2 | 1"))),
    parse("Q0=I1&!I2|1"),
  );
});
test("Memory, NC, parallel paths, resettable timers and scan order", () => {
  const p = starter();
  p.timing = "fixed";
  p.units[2].code = "T0(30) = I0\nQ0=T0\nM0 = T0 | M0 & !I7\nQ1=M0";
  const e = new Engine(p, trace);
  assert.equal(advance(e, 2).cpus.u3.bits.Q0, false);
  assert.equal(advance(e, 1).cpus.u3.bits.Q0, true);
  e.toggle("u1");
  const c = advance(e, 1).cpus.u3;
  assert.equal(c.timers.T0, 0);
  assert.equal(c.bits.Q0, false);
  assert.equal(c.bits.Q1, true);
});
test("Feedback between controllers uses the previous committed scan", () => {
  const p = starter();
  p.units.unshift(unit("plc", "u6", 12, 12));
  p.wires.push({ from: "u3.Q0", to: "u6.I0" });
  const e = new Engine(p, trace);
  assert.equal(advance(e, 1).ports["u6.Q0"], false);
  assert.equal(advance(e, 1).ports["u6.Q0"], true);
});
test("Combinations raise and clear layer alarms independently", () => {
  const e = sample();
  for (const fault of ["logic", "coil", "heartbeat", "deadline"])
    e.fault(fault, "u3");
  const s = advance(e, 3);
  assert.equal(s.dt, 32);
  assert.equal(s.cpus.u3.count, 0);
  assert.ok(
    s.events.some(
      (x) =>
        x.layer === "Correlation" &&
        x.message.includes("Logic") &&
        x.message.includes("Execution"),
    ),
  );
  for (const fault of ["logic", "coil", "heartbeat", "deadline"])
    e.fault(fault, "u3");
  advance(e, 30);
  assert.deepEqual(s.warnings, []);
  assert.equal(s.cpus.u3.count, 30);
});
test("Jams, blocked sorting, misrouting and feedback faults affect the plant", () => {
  const e = sample();
  e.fault("jam", "");
  const s = advance(e, 20);
  assert.equal(s.position, 0);
  assert.match(s.warnings.join(), /no movement/);
  e.fault("jam", "");
  e.fault("presence", "");
  advance(e, 100);
  assert.equal(s.delivered, 0);
  assert.match(s.warnings.join(), /blocked/);
  e.fault("presence", "");
  e.fault("route", "");
  advance(e, 1);
  assert.equal(s.actual, "B");
  assert.match(s.warnings.join(), /misrouted/);
  e.fault("bin", "");
  advance(e, 22);
  assert.equal(s.ports["u3.I3"], true);
  assert.match(s.warnings.join(), /feedback/);
});
test("Replay is deterministic and event history bounded", () => {
  const e = sample(),
    other = sample();
  for (const a of [e, other]) {
    for (let i = 0; i < 410; i++) {
      a.toggle("u1");
      a.step();
    }
    assert.equal(a.state.events.length, 300);
  }
  assert.deepEqual(e.state, other.state);
});
test("Opening one branch drops its input without disturbing a shared source", () => {
  const p = starter();
  p.wires.push({ from: "u1.OUT", to: "u3.I6" });
  const engine = new Engine(p, trace);
  engine.step();
  engine.breakWire("u3.I0");
  const s = advance(engine, 2);
  assert.equal(s.moving, false);
  assert.equal(s.ports["u3.I6"], true);
  assert.equal(s.signals["u3.I0"], "122");
  assert.match(s.warnings.join(), /lost a high signal/);
  engine.breakWire("u3.I0");
  advance(engine, 165);
  assert.equal(s.signals["u3.I0"].length, 160);
  assert.equal(s.moving, true);
  assert.deepEqual(s.warnings, []);
});
