import { useState, useEffect, useRef } from "react";
import {
  Cpu,
  Cable,
  Box,
  Radio,
  Timer,
  RotateCcw,
  Play,
  Pause,
  Download,
} from "lucide-react";
type Fault = { scan: number; kind: string };
type Frame = {
  seq: number;
  ms: number;
  dt_ns: number;
  heartbeat: number;
  present: number;
  select_b: number;
  coil_a: number;
  coil_b: number;
  bin: string;
  expected_bin: string;
  hash: string;
  layers: string[];
  cluster: string[];
  active: string[];
};
type Data = {
  frames: Frame[];
  events: { scan: number; layer: string; reason: string }[];
  baseline: string;
  actual: string;
  faults: Fault[];
};
const locations = [
  [13, 50],
  [40, 50],
  [66, 50],
  [87, 50],
  [40, 16],
];
const names = [
  "Input module",
  "PLC CPU",
  "Output module",
  "Bin sensor",
  "Watchdog",
];
const icons = [Radio, Cpu, Cable, Box, Timer];
const faults = [
  ["logic", "Logic change", "Compare a modified ladder snapshot"],
  ["route", "Route switch", "Jump to an occupied scan and swap routes"],
  ["coil", "Coil mismatch", "Invert output A for 50 scans"],
  ["deadline", "Scan overrun", "Stretch one interval to 32 ms"],
  ["heartbeat", "Frozen counter", "Hold the scan counter for 50 scans"],
  ["bin", "Bin disagreement", "Change the virtual bin feedback"],
];
let saved: { faults: Fault[]; index: number; xy: number[][] } = {
  faults: [],
  index: 0,
  xy: locations,
};
export default function Lab() {
  const [data, set] = useState<Data>(),
    [index, seek] = useState(0),
    [running, run] = useState(false),
    [speed, rate] = useState(0.25),
    [xy, place] = useState(saved.xy),
    [selected, pick] = useState(1),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const drag = useRef<number | null>(null);
  async function load(faults: Fault[], at: number) {
    run(false);
    wait(true);
    fail("");
    try {
      const r = await fetch("/api/lab", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ faults }),
      });
      if (!r.ok)
        throw Error(
          "Unable to load the session. Reset the lab or check the server.",
        );
      const d = await r.json();
      set(d);
      seek(at);
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    load(saved.faults, saved.index);
  }, []);
  useEffect(() => {
    if (data) saved = { faults: data.faults, index, xy };
  }, [data, index, xy]);
  useEffect(() => {
    if (!running || !data) return;
    const start = performance.now(),
      base = data.frames[index].ms;
    let i = index,
      handle = 0;
    const tick = (now: number) => {
      const t = base + (now - start) * speed;
      while (i + 1 < data.frames.length && data.frames[i + 1].ms <= t) i++;
      seek(i);
      if (i === data.frames.length - 1) run(false);
      else handle = requestAnimationFrame(tick);
    };
    handle = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(handle);
  }, [running, speed, data]);
  if (!data)
    return (
      <div className="card inset">
        {error || "Loading the sorter recording…"}
      </div>
    );
  const f = data.frames[index],
    end = data.frames.length - 1;
  const logs = data.events.filter((e) => e.scan <= f.seq).reverse();
  const details = [
    ["Presence " + f.present, "Route B " + f.select_b],
    [
      "Scan " + f.seq,
      f.hash == data.baseline ? "Approved logic" : "Hash mismatch",
    ],
    ["Coil A " + f.coil_a, "Coil B " + f.coil_b],
    ["Reading " + f.bin, "Expected " + f.expected_bin],
    [(f.dt_ns / 1e6).toFixed(3) + " ms", "Count " + f.heartbeat],
  ];
  const layers = ["", "Logic", "Execution", "Process", "Runtime"];
  const jump = (v: number) => {
    run(false);
    seek(v);
  };
  const info = [
    "ClassicLadder inputs I0 and I1 indicate parcel presence and route B.",
    "The approved ladder file is checked by SHA-256. The program snapshot in this frame is " +
      f.hash,
    "A is active for presence and route A. B is active for presence and route B.",
    "Simulated feedback follows the output coils. Both coils or an unexpected destination indicate disagreement.",
    "Intervals over 12 ms breach the lab deadline. Intervals over 25 ms expire the simulated watchdog. The counter must advance by one.",
  ];
  return (
    <div className="lab">
      <div className="card">
        <div className="line inset wrap">
          <h3>Sorter rack</h3>
          <span>
            ClassicLadder replay · {f.seq} / {end + 1} scans
          </span>
        </div>
        <div
          className="rack"
          onPointerUp={() => (drag.current = null)}
          onPointerCancel={() => (drag.current = null)}
          onPointerMove={(e) => {
            const j = drag.current;
            if (j === null) return;
            const b = e.currentTarget.getBoundingClientRect();
            place(
              xy.map((p, k) =>
                k === j
                  ? [
                      Math.max(
                        11,
                        Math.min(89, (100 * (e.clientX - b.left)) / b.width),
                      ),
                      Math.max(
                        16,
                        Math.min(84, (100 * (e.clientY - b.top)) / b.height),
                      ),
                    ]
                  : p,
              ),
            );
          }}
        >
          <svg width="100%" height="100%">
            {[
              [0, 1],
              [1, 2],
              [2, 3],
              [1, 4],
            ].map(([a, b]) => (
              <line
                key={b}
                x1={xy[a][0] + "%"}
                y1={xy[a][1] + "%"}
                x2={xy[b][0] + "%"}
                y2={xy[b][1] + "%"}
                stroke={f.layers.includes(layers[b]) ? "#ff816d" : "#67d6c8"}
                strokeWidth="3"
                strokeDasharray="6 3"
              />
            ))}
          </svg>
          {xy.map(([x, y], j) => {
            const Icon = icons[j];
            return (
              <button
                key={j}
                className={
                  "module " +
                  (selected === j ? "focus " : "") +
                  (f.layers.includes(layers[j]) ? "fault" : "")
                }
                style={{ left: x + "%", top: y + "%" }}
                onClick={() => pick(j)}
                onPointerDown={(e) => {
                  pick(j);
                  drag.current = j;
                  e.currentTarget.setPointerCapture(e.pointerId);
                }}
              >
                <Icon size={21} />
                <b>{names[j]}</b>
                {details[j].map((x) => (
                  <span key={x}>{x}</span>
                ))}
              </button>
            );
          })}
          <small>Drag modules to arrange · Select to inspect</small>
        </div>
        <div className="inset">
          <div className="line wrap">
            <button
              className="primary"
              disabled={busy}
              onClick={() => {
                if (index === end) seek(0);
                run(!running);
              }}
            >
              {running ? <Pause /> : <Play />}
              {running ? "Pause" : "Run"}
            </button>
            <button onClick={() => jump(Math.min(end, index + 1))}>
              Step +1
            </button>
            <select
              aria-label="Replay speed"
              value={speed}
              onChange={(e) => rate(+e.target.value)}
            >
              {[0.1, 0.25, 0.5, 1].map((x) => (
                <option key={x} value={x}>
                  {x}×
                </option>
              ))}
            </select>
            <code>{(f.ms / 1000).toFixed(3)} s</code>
            <button
              onClick={() => {
                place(locations);
                load([], 0);
              }}
              disabled={busy}
            >
              <RotateCcw size={15} /> Reset lab
            </button>
          </div>
          <input
            className="labrange"
            type="range"
            aria-label="Lab scan"
            value={index}
            min={0}
            max={end}
            onChange={(e) => jump(+e.target.value)}
          />
          <b>{names[selected]}</b>
          <p className="labinfo">{info[selected]}</p>
          {f.active.length > 0 && (
            <p className="red">Simulated · {f.active.join(" + ")}</p>
          )}
          {error && <p className="error">{error}</p>}
        </div>
      </div>
      <div className="card inset">
        <h3>Manual faults</h3>
        <p className="labinfo">
          Select a fault to pause at its first scan. Combine faults here or
          resume to see recovery.
        </p>
        {faults.map(([kind, label, desc]) => (
          <button
            key={kind}
            className="inject"
            disabled={
              busy || data.faults.length >= 50 || f.active.includes(kind)
            }
            onClick={() => {
              const next =
                kind === "route"
                  ? data.frames.findIndex(
                      (r, i) =>
                        i >= index &&
                        i > 0 &&
                        r.present &&
                        data.frames[i - 1].present,
                    )
                  : index;
              if (next < 0) {
                fail("Rewind to a parcel before switching routes.");
                return;
              }
              load([...data.faults, { scan: next + 1, kind }], next);
            }}
          >
            <b>+ {label}</b>
            <small>{desc}</small>
          </button>
        ))}
        <button
          className="secondary"
          disabled={!data.faults.length || busy}
          onClick={() => load(data.faults.slice(0, -1), index)}
        >
          Undo last fault
        </button>
        <p className="labinfo">
          {data.faults.length} / 50 injections · Reset clears this session.
        </p>
      </div>
      <div className="card lablog">
        <div className="line inset wrap">
          <h3>Integrity events · {logs.length}</h3>
          <button
            className="secondary"
            onClick={() => {
              const a = document.createElement("a");
              a.href = URL.createObjectURL(
                new Blob([JSON.stringify(data)], { type: "application/json" }),
              );
              a.download = "sorter-session.json";
              a.click();
              setTimeout(() => URL.revokeObjectURL(a.href), 1000);
            }}
          >
            <Download /> Export session
          </button>
        </div>
        <div className="inset">
          {f.cluster.length
            ? "Correlated within 250 ms · " + f.cluster.join(" + ")
            : "No active multi-layer correlation"}
        </div>
        {logs.map((e) => (
          <button
            key={e.scan + e.layer}
            className="event"
            onClick={() => jump(e.scan - 1)}
          >
            <code>#{e.scan}</code>
            <b className={e.layer === "Correlation" ? "violet" : "red"}>
              {e.layer}
            </b>
            <span>{e.reason}</span>
          </button>
        ))}
        <p className="muted">
          Measured scan intervals, ladder counter and I/O · Simulated bin
          feedback and fault overlays. Correlation shows co-occurrence, not
          cause.
        </p>
      </div>
    </div>
  );
}
