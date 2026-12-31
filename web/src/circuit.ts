// A small, deterministic virtual PLC. Project files contain data only.
export const tags = (prefix: string, n = 8) =>
  Array.from({ length: n }, (_, i) => prefix + i);
export const addresses = [
  ...tags("I"),
  ...tags("Q"),
  ...tags("M"),
  ...tags("T", 4),
  "1",
  "0",
];
export type Rung = {
  inverted?: boolean;
  coil: string;
  delay: number;
  branches: string[][];
};
export type Bits = Record<string, boolean>;
export type ModuleKind = keyof typeof specs;
export const specs = {
  plc: { title: "PLC", inputs: tags("I"), outputs: tags("Q") },
  sensors: {
    title: "Belt sensors",
    inputs: [],
    outputs: ["Present", "Route B", "Bin A", "Bin B"],
  },
  drive: {
    title: "Sorter drive",
    inputs: ["Motor", "Gate A", "Gate B"],
    outputs: [],
  },
  toggle: { title: "Switch", inputs: [], outputs: ["OUT"] },
  clock: { title: "Clock", inputs: [], outputs: ["Pulse"] },
  relay: { title: "Relay", inputs: ["IN"], outputs: ["NO", "NC"] },
  lamp: { title: "Lamp", inputs: ["IN"], outputs: [] },
} as const;
export type Unit = {
  id: string;
  kind: ModuleKind;
  x: number;
  y: number;
  name: string;
  code: string;
  on: boolean;
};
export type Wire = { from: string; to: string };
export type Project = {
  version: 1;
  units: Unit[];
  wires: Wire[];
  timing: "fixed" | "recorded";
};
export const key = (id: string, port: string) => id + "." + port;
export const defaultCode =
  "Q0 = I0\nQ1 = I0 & I1 & !I2\nQ2 = I0 & I1 & I2\nQ3 = I3 | I4";
export function unit(
  kind: ModuleKind,
  id: string,
  x: number,
  y: number,
  name: string = specs[kind].title,
): Unit {
  return {
    kind,
    id,
    x,
    y,
    name,
    code: kind === "plc" ? "Q0 = I0" : "",
    on: kind === "toggle",
  };
}
export function starter(): Project {
  return {
    version: 1,
    timing: "recorded",
    units: [
      unit("toggle", "u1", 45, 33, "Enable"),
      unit("sensors", "u2", 45, 170),
      { ...unit("plc", "u3", 347, 33, "PLC 1"), code: defaultCode },
      unit("drive", "u4", 650, 33),
      unit("lamp", "u5", 650, 242, "Sorted"),
    ],
    wires: [
      ["u1.OUT", "u3.I0"],
      ...specs.sensors.outputs.map((p, i) => ["u2." + p, "u3.I" + (i + 1)]),
      ...specs.drive.inputs.map((p, i) => ["u3.Q" + i, "u4." + p]),
      ["u3.Q3", "u5.IN"],
    ].map(([from, to]) => ({ from, to })),
  };
}

export function parse(code: string): Rung[] {
  if (typeof code !== "string" || code.length > 3000)
    throw Error("Use at most 3,000 characters per PLC.");
  const rungs: Rung[] = [];
  const coils = new Set<string>();
  code.split("\n").forEach((line, i) => {
    const fail = (msg: string) => Error(`Line ${i + 1} · ${msg}`);
    const s = line.trim().toUpperCase();
    if (!s) return;
    const m = /^([QM][0-7]|T[0-3])\s*(?:\((\d{1,5})\))?\s*=\s*(.+)$/.exec(s);
    if (!m) throw fail("Expected Q0 = I0 & !I1 or T0(500) = I0");
    const [, coil, ms, body] = m;
    if (coils.has(coil)) throw fail("Only one rung can write " + coil);
    coils.add(coil);
    if (coil.startsWith("T") ? !ms || +ms < 1 || +ms > 60000 : !!ms)
      throw fail("Only T0–T3 take a delay of 1–60000 ms.");
    const branches = body
      .split("|")
      .map((b) => b.split("&").map((a) => a.trim()));
    if (branches.length > 6 || branches.some((b) => b.length > 8))
      throw fail("Limit each rung to 6 branches of 8 contacts.");
    for (const a of branches.flat())
      if (!addresses.includes(a.replace(/^!/, "")))
        throw fail("Invalid contact " + (a || "(empty)"));
    rungs.push({ coil, delay: Number(ms || 0), branches });
  });
  return rungs;
}
export const format = (rows: Rung[]) =>
  rows
    .map(
      (r) =>
        r.coil +
        (r.delay ? "(" + r.delay + ")" : "") +
        " = " +
        r.branches.map((b) => b.join(" & ")).join(" | "),
    )
    .join("\n");
export function validate(raw: unknown): Project {
  const p = raw as Project;
  if (
    !p ||
    p.version !== 1 ||
    !["fixed", "recorded"].includes(p.timing) ||
    !Array.isArray(p.units) ||
    p.units.length > 24 ||
    !Array.isArray(p.wires) ||
    p.wires.length > 96
  )
    throw Error("Invalid project or size limit exceeded.");
  const ids = new Set<string>(),
    inputs = new Set<string>(),
    outputs = new Set<string>();
  const units = p.units.map((u) => {
    if (
      typeof u?.id !== "string" ||
      !/^u[1-9]\d{0,3}$/.test(u.id) ||
      ids.has(u.id) ||
      typeof u.kind !== "string" ||
      !Object.hasOwn(specs, u.kind) ||
      typeof u.name !== "string" ||
      !u.name.trim() ||
      u.name.length > 22 ||
      typeof u.on !== "boolean" ||
      !Number.isFinite(u.x) ||
      !Number.isFinite(u.y) ||
      u.x < 12 ||
      u.y < 12 ||
      u.x > 2200 ||
      u.y > 1600
    )
      throw Error("Invalid module");
    ids.add(u.id);
    const spec = specs[u.kind];
    spec.inputs.forEach((a) => inputs.add(key(u.id, a)));
    spec.outputs.forEach((a) => outputs.add(key(u.id, a)));
    if (u.kind === "plc") parse(u.code);
    return {
      id: u.id,
      kind: u.kind,
      x: u.x,
      y: u.y,
      on: u.on,
      name: u.name,
      code: u.kind === "plc" ? u.code : "",
    };
  });
  for (const kind of ["drive", "sensors"])
    if (units.filter((u) => u.kind === kind).length > 1)
      throw Error("One " + kind + " module per belt.");
  const wires = p.wires.map((w) => {
    if (!outputs.has(w?.from) || !inputs.delete(w?.to))
      throw Error("Connect an output to an unused input.");
    return { from: w.from, to: w.to };
  });
  return { version: 1, timing: p.timing, units, wires };
}

export const anomalies = {
  logic: "Invert first rung",
  coil: "Flip Q1 output",
  heartbeat: "Freeze heartbeat",
  deadline: "Scan overrun",
  presence: "Block photoeye",
  route: "Reverse route bit",
  bin: "Swap bin feedback",
  jam: "Jam conveyor",
};
export type Fault = keyof typeof anomalies;
export type EventRow = {
  scan: number;
  ms: number;
  layer: string;
  message: string;
};
type Processor = {
  bits: Bits;
  timers: Record<string, number>;
  power: boolean[][][];
  count: number;
};
export type State = {
  scan: number;
  ms: number;
  dt: number;
  ports: Bits;
  cpus: Record<string, Processor>;
  parcel: number;
  position: number;
  route: string;
  actual: string;
  moving: boolean;
  delivered: number;
  wrong: number;
  broken: Bits;
  signals: Record<string, string>;
  faults: Partial<Record<Fault, string>>;
  events: EventRow[];
  warnings: string[];
  switches: Bits;
};
export function contact(tag: string, bits: Bits): boolean {
  const a = tag.replace(/^!/, "");
  const bit = a === "1" || (a !== "0" && !!bits[a]);
  return tag.startsWith("!") ? !bit : bit;
}
export function execute(rows: Rung[], cpu: Processor, dt: number) {
  cpu.power = [];
  for (const r of rows) {
    let energized = false;
    cpu.power.push(
      r.branches.map((b) => {
        let path = true;
        const values = b.map((a) => {
          path = path && contact(a, cpu.bits);
          return path;
        });
        energized ||= path;
        return values;
      }),
    );
    if (r.inverted) energized = !energized;
    if (r.delay) {
      const elapsed = energized
        ? Math.min(r.delay, (cpu.timers[r.coil] || 0) + dt)
        : 0;
      cpu.timers[r.coil] = elapsed;
      energized = elapsed >= r.delay;
    }
    cpu.bits[r.coil] = energized;
  }
}

export class Engine {
  project: Project;
  trace: number[];
  programs: Record<string, Rung[]> = {};
  wires: Record<string, string> = {};
  state: State;
  recent = new Map<string, number>();
  last = new Set<string>();
  cluster = "";
  stalled = 0;
  constructor(project: Project, trace: number[]) {
    this.project = validate(project);
    this.trace = trace;
    this.state = {
      scan: 0,
      ms: 0,
      dt: 0,
      ports: {},
      cpus: {},
      parcel: 1,
      position: 0,
      route: "A",
      actual: "",
      moving: false,
      delivered: 0,
      wrong: 0,
      faults: {},
      broken: {},
      signals: {},
      events: [],
      warnings: [],
      switches: {},
    };
    for (const u of this.project.units) {
      if (u.kind === "plc") {
        this.programs[u.id] = parse(u.code);
        this.state.cpus[u.id] = { bits: {}, timers: {}, power: [], count: 0 };
      }
      if (u.kind === "toggle") this.state.switches[u.id] = u.on;
    }
    for (const w of this.project.wires) this.wires[w.to] = w.from;
    this.sources();
  }
  log(layer: string, message: string) {
    const s = this.state;
    s.events.unshift({ scan: s.scan, ms: s.ms, layer, message });
    s.events.length = Math.min(s.events.length, 300);
  }
  breakWire(pin: string) {
    if (!this.wires[pin]) return;
    const open = this.state.broken;
    if (open[pin]) delete open[pin];
    else open[pin] = true;
    this.log("Operator", pin + (open[pin] ? " wire opened" : " wire restored"));
  }
  toggle(id: string) {
    const s = this.state;
    s.switches[id] = !s.switches[id];
    this.log("Operator", id + " switched " + (s.switches[id] ? "on" : "off"));
    this.sources();
  }
  fault(f: Fault, target: string) {
    const s = this.state;
    const off = !!s.faults[f];
    if (off) target = s.faults[f]!;
    if (f === "logic") {
      const first = this.programs[target]?.[0];
      if (!first) return;
      first.inverted = !off;
    }
    if (off) delete s.faults[f];
    else s.faults[f] = target || "belt";
    this.log(
      "Operator",
      anomalies[f] +
        (off ? " cleared" : " enabled") +
        (target ? " · " + target : ""),
    );
  }
  sources() {
    const s = this.state;
    const seen = s.position >= 960 && s.actual;
    const bin = seen && s.faults.bin ? (seen === "A" ? "B" : "A") : seen;
    for (const { kind, id } of this.project.units) {
      if (kind === "toggle") s.ports[key(id, "OUT")] = s.switches[id];
      if (kind === "clock") s.ports[key(id, "Pulse")] = s.ms % 1000 < 500;
      if (kind === "sensors") {
        s.ports[key(id, "Present")] =
          s.position >= 550 && s.position < 800 && !s.faults.presence;
        s.ports[key(id, "Route B")] = (s.route === "B") !== !!s.faults.route;
        s.ports[key(id, "Bin A")] = bin === "A";
        s.ports[key(id, "Bin B")] = bin === "B";
      }
    }
  }
  nextDt() {
    if (this.state.faults.deadline) return 32;
    return this.project.timing === "fixed"
      ? 10
      : this.trace[this.state.scan % this.trace.length];
  }
  step() {
    const s = this.state,
      dt = this.nextDt(),
      f = s.faults;
    s.scan++;
    s.dt = dt;
    s.ms += dt;
    const alerts = new Map<string, string>();
    const warn = (layer: string, message: string) =>
      alerts.set(layer + " " + message, layer);
    if (dt > 12)
      warn(
        "Runtime",
        dt > 25 ? "Watchdog expired (>25 ms)" : "Scan exceeded 12 ms",
      );
    this.sources();
    const sample = (k: string) => {
      const wire = this.wires[k];
      if (!wire) {
        s.ports[k] = false;
        return;
      }
      const source = !!s.ports[wire];
      s.ports[k] = source && !s.broken[k];
      if (source !== s.ports[k]) warn("Wiring", k + " lost a high signal");
      // 0 low, 1 driven high, 2 high at source only. Retain 160 scans.
      s.signals[k] = (
        (s.signals[k] || "") + (s.ports[k] ? "1" : source ? "2" : "0")
      ).slice(-160);
    };
    // Sample all inputs before evaluating any controller. No combinational recursion.
    for (const { kind, id } of this.project.units) {
      if (kind === "lamp" || kind === "drive") continue;
      for (const pin of specs[kind].inputs) {
        const k = key(id, pin);
        sample(k);
      }
    }
    for (const { kind, id, name } of this.project.units) {
      const bit = (a: string) => s.ports[key(id, a)];
      if (kind === "relay") {
        s.ports[key(id, "NO")] = bit("IN");
        s.ports[key(id, "NC")] = !bit("IN");
      }
      if (kind !== "plc") continue;
      const c = s.cpus[id];
      for (const pin of specs.plc.inputs) c.bits[pin] = bit(pin);
      if (f.heartbeat !== id) c.count++;
      if (this.lastCount(id, c.count))
        warn("Runtime", name + " · heartbeat stalled");
      const changed = this.programs[id][0]?.inverted;
      if (changed)
        warn(
          "Logic",
          name + " · first rung negated relative to applied program",
        );
      execute(this.programs[id], c, dt);
      for (const pin of specs.plc.outputs) {
        const intended = !!c.bits[pin];
        s.ports[key(id, pin)] = intended !== (pin === "Q1" && f.coil === id);
        if (s.ports[key(id, pin)] !== intended)
          warn("Execution", name + " · " + pin + " differs from coil");
      }
    }
    // Plant actuators and lamps use the newly committed output image.
    let motor = false,
      a = false,
      b = false;
    for (const { kind, id } of this.project.units) {
      if (kind !== "drive" && kind !== "lamp") continue;
      for (const port of specs[kind].inputs) {
        const k = key(id, port);
        sample(k);
      }
      if (kind === "drive") {
        motor = s.ports[key(id, "Motor")];
        a = s.ports[key(id, "Gate A")];
        b = s.ports[key(id, "Gate B")];
      }
    }
    if (a && b) warn("Execution", "Both gates energized");
    if (s.position >= 550 && s.position < 800) {
      const sensor = this.project.units.find((u) => u.kind === "sensors");
      if (sensor && !s.ports[key(sensor.id, "Present")])
        warn("Process", "Photoeye missed parcel");
      if (sensor && s.ports[key(sensor.id, "Route B")] !== (s.route === "B"))
        warn("Process", "Route sensor disagrees with parcel");
    }
    if (s.position >= 960 && s.actual) {
      const sensor = this.project.units.find((u) => u.kind === "sensors");
      if (sensor && !s.ports[key(sensor.id, "Bin " + s.actual)])
        warn("Process", "Bin feedback disagrees with delivery");
    }
    s.moving = motor && !f.jam;
    if (s.moving) {
      if (s.position < 800 && s.position + dt >= 800) {
        if (a === b) {
          s.position = 799.999;
          s.moving = false;
          warn("Execution", "Sorting blocked · select exactly one gate");
        } else {
          s.actual = a ? "A" : "B";
          this.log("Sorter", "Parcel " + s.parcel + " → " + s.actual);
        }
      }
      if (s.moving) s.position += dt;
    }
    this.stalled = motor && !s.moving ? this.stalled + dt : 0;
    if (this.stalled >= 100)
      warn("Process", "Motor commanded with no movement");
    if (s.actual && s.actual !== s.route)
      warn("Process", "Parcel " + s.parcel + " misrouted to " + s.actual);

    if (s.position >= 1200) {
      s.delivered++;
      if (s.actual !== s.route) s.wrong++;
      s.position -= 1200;
      s.actual = "";
      s.parcel++;
      s.route = "ABBA"[(s.parcel - 1) % 4];
    }
    for (const [text, layer] of alerts) {
      if (!this.last.has(text)) this.log(layer, text.slice(layer.length + 1));
      this.recent.set(layer, s.ms);
    }
    for (const text of this.last)
      if (!alerts.has(text)) this.log("Cleared", text);
    this.last = new Set(alerts.keys());
    const group = [...this.recent]
      .filter(([, t]) => s.ms - t <= 250)
      .map(([k]) => k)
      .sort();
    const cluster = group.length > 1 ? group.join(" + ") : "";
    if (cluster && cluster !== this.cluster)
      this.log("Correlation", cluster + " within 250 ms");
    this.cluster = cluster;
    s.warnings = [...alerts.keys()];
  }
  counts: Record<string, number> = {};
  lastCount(id: string, n: number) {
    const prev = this.counts[id] || 0;
    this.counts[id] = n;
    return prev === n;
  }
}
