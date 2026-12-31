import MultiPLC from "./MultiPLC";
import Simulator from "./Simulator";
import { CircuitBoard, Cpu } from "lucide-react";
import Lab from "./Lab";
import { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  ArrowUpRight,
  ChevronDown,
  ChevronRight,
  CircleAlert,
  CircleCheck,
  Database,
  Download,
  FlaskConical,
  History,
  Layers,
  Monitor,
  Pause,
  Play,
  Plus,
  Radio,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  SkipBack,
  X,
  ChartNoAxesColumn,
} from "lucide-react";
import "@fontsource-variable/inter/index.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import Twin from "./Twin";
import "./style.css";

type Run = {
  id: string;
  batch: string;
  created: number;
  status: string;
  mode: string;
  model: string;
  scenario: string;
  rep: number;
  duration: number;
  note?: string;
  attempt: number;
};
type Decision = {
  parcel: number;
  t: number;
  detector: string;
  kind: string;
  reason: string;
  value?: number;
  limit?: number;
  rolling_mm?: number;
  rolling_limit_mm?: number;
  observation_seq?: number;
};
type Sample = [number, number, string, number, string];
type Data = {
  events: Decision[];
  intervals: number[];
  observations: Sample[];
  elapsed: number;
  partial?: boolean;
};
const empty: Data = { events: [], intervals: [], observations: [], elapsed: 0 };
const models: Record<string, string> = {
  reference: "Measured reference",
  fixed: "Fixed period",
  independent: "Independent",
  recorded: "Recorded order",
  correlated: "Correlated blocks",
  live: "Live capture",
};
const scenarios: Record<string, string> = {
  showcase: "Mixed demonstration",
  normal: "Normal operation",
  delay: "Delayed confirmation",
  drift: "Position drift",
  stale: "Stale reports",
  conflict: "Bin conflict",
};
const detectors: Record<string, string> = {
  D4: "Hybrid IDS",
  D1: "Baseline",
  D2: "Timing rule",
  D3: "Baseline + statistics",
};
const colors: Record<string, string> = {
  motion: "red",
  destination: "red",
  warning: "gold",
  resolved: "teal",
  verified: "teal",
};
const titles: Record<string, string> = {
  motion: "Motion anomaly",
  destination: "Bin mismatch",
  warning: "Unverified destination",
  resolved: "Warning resolved",
  verified: "Destination verified",
};
const statuses = ["running", "queued", "complete", "invalid", "interrupted"];
const time = (t: number) =>
  "00:" +
  Math.floor(t).toString().padStart(2, "0") +
  "." +
  (Math.floor(t * 1000 + 1e-8) % 1000).toString().padStart(3, "0");
const short = (s: string) => s.slice(0, 6).toUpperCase();
const runTitle = (r: Run) => scenarios[r.scenario] + " · " + short(r.id);
async function request(url: string, body?: unknown) {
  const r = await fetch(
    "/api/" + url,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : undefined,
  );
  if (!r.ok) throw Error((await r.json()).detail || r.statusText);
  return r.json();
}
function Select({
  value,
  set,
  opts,
  label,
}: {
  value: string;
  set: (s: string) => void;
  opts: Record<string, string>;
  label: string;
}) {
  return (
    <div className="select">
      <select
        aria-label={label}
        value={value}
        onChange={(e) => set(e.target.value)}
      >
        {Object.entries(opts).map(([k, v]) => (
          <option key={k} value={k}>
            {v}
          </option>
        ))}
      </select>
      <ChevronDown size={14} />
    </div>
  );
}
function Modal({
  close,
  start,
}: {
  close: () => void;
  start: (id: string, batch: boolean) => void;
}) {
  const [live, L] = useState(false),
    [s, S] = useState("showcase"),
    [m, M] = useState("reference"),
    [n, N] = useState("1"),
    [duration, D] = useState("30"),
    [err, E] = useState(""),
    [busy, B] = useState(false);
  const ms = m == "all" ? Object.keys(models).filter((k) => k != "live") : [m];
  const sc = s == "all" ? Object.keys(scenarios).slice(1) : [s];
  const count = ms.length * sc.length * +n;
  const submit = async () => {
    B(true);
    try {
      const r = await request("batches", {
        mode: live ? "live" : "study",
        duration: +duration,
        repeats: live ? 1 : +n,
        scenarios: live ? [s] : sc,
        models: live ? ["reference"] : ms,
      });
      start(r.ids[0], !live && count > 1);
    } catch (e) {
      E(String(e));
      B(false);
    }
  };
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key == "Escape") close();
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  return (
    <div className="shade" onClick={close}>
      <section
        className="modal"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label="New experiment"
      >
        <div className="line">
          <h2>New experiment</h2>
          <button className="icon" aria-label="Close" onClick={close}>
            <X />
          </button>
        </div>
        <div className="switch">
          {["Recorded timing", "Live capture"].map((v, i) => (
            <button
              key={i}
              className={+live == i ? "active" : ""}
              onClick={() => {
                L(!!i);
                if (i && s == "all") S("showcase");
              }}
            >
              {i ? <Radio /> : <History />}
              {v}
            </button>
          ))}
        </div>
        <p>
          {live
            ? "Measure new ClassicLadder timing on this laptop. Keep it awake until the run ends."
            : "Run a repeatable simulation in the background. Each run compares all four detectors."}
        </p>
        <label>Scenario</label>
        <Select
          label="Scenario"
          opts={
            live
              ? scenarios
              : { ...scenarios, all: "All five research scenarios" }
          }
          value={s}
          set={S}
        />
        {!live && (
          <>
            <label>Timing model</label>
            <Select
              label="Timing model"
              opts={{
                ...Object.fromEntries(Object.entries(models).slice(0, -1)),
                all: "Four models and measured reference",
              }}
              value={m}
              set={M}
            />
          </>
        )}
        <div className="pair">
          <div>
            <label>Duration</label>
            <Select
              label="Duration"
              opts={{ 10: "10 seconds", 30: "30 seconds", 59: "59 seconds" }}
              value={duration}
              set={D}
            />
          </div>
          {!live && (
            <div>
              <label>Repeats</label>
              <Select
                label="Repeats"
                opts={{
                  1: "1 repeat",
                  3: "3 repeats",
                  5: "5 repeats",
                  10: "10 repeats",
                }}
                value={n}
                set={N}
              />
            </div>
          )}
        </div>
        {err && <p className="error">{err}</p>}
        <div className="line footer">
          <small>
            {live
              ? "1 live run"
              : count + " runs · " + count * 4 + " evaluations"}
          </small>
          <button disabled={busy} className="primary" onClick={submit}>
            <Play />
            {live ? "Start capture" : "Start experiment"}
          </button>
        </div>
      </section>
    </div>
  );
}
function Timing({ series }: { series: number[] }) {
  const s = series.slice(-180).map((x) => x / 1e6 - 10),
    range = Math.max(0.4, ...s.map(Math.abs)) * 1.06;
  const path = s
    .map(
      (v, i) =>
        (i ? "L" : "M") +
        ((i * 760) / 179).toFixed(2) +
        " " +
        (49 - (v / range) * 42).toFixed(2),
    )
    .join(" ");
  return (
    <section className="card wave">
      <div className="line">
        <h3>Scan intervals</h3>
        <div className="legend">
          <i />
          Observed <i className="dash" />
          Target 10 ms
        </div>
      </div>
      <div className="plot">
        <div>
          {[10 + range, 10, 10 - range].map((v) => (
            <span key={v}>{v.toFixed(2)}</span>
          ))}
        </div>
        <svg
          viewBox="0 0 760 98"
          preserveAspectRatio="none"
          aria-label="Recent scan interval measurements in milliseconds"
        >
          {[7, 28, 49, 70, 91].map((v) => (
            <path
              key={v}
              d={`M0 ${v}H760`}
              stroke={v === 49 ? "#9b9fab" : "#e8ebf0"}
              strokeDasharray={v === 49 ? "5 4" : ""}
            />
          ))}
          <path
            d={path}
            stroke="#6d55df"
            strokeWidth="1.6"
            vectorEffect="non-scaling-stroke"
            fill="none"
            strokeLinejoin="round"
          />
        </svg>
      </div>
      <div className="axis">
        <span>ms</span>
        <span>Last {s.length} scans</span>
      </div>
    </section>
  );
}
function MonitorView({
  r,
  det,
  setDet,
}: {
  r: Run;
  det: string;
  setDet: (s: string) => void;
}) {
  const [data, A] = useState<Data>(empty),
    [t, T] = useState(0),
    [play, P] = useState(false),
    [rate, R] = useState("0.5"),
    [err, E] = useState(""),
    [filter, F] = useState("all");
  const [selected, choose] = useState<Decision | null>(null);
  const live = r.status == "running" && r.mode == "live";
  const latest = useRef<Data>(empty);
  const wasLive = useRef(false);
  useEffect(() => {
    let active = true,
      socket: WebSocket | undefined,
      timer: number,
      stale: number;
    if (live) {
      wasLive.current = true;
      const connect = () => {
        const watchdog = () => {
          clearTimeout(stale);
          stale = window.setTimeout(() => {
            if (active)
              E(
                "Live readings have stopped. Displaying the last received sample.",
              );
          }, 2500);
        };
        watchdog();
        socket = new WebSocket(
          "ws://" +
            location.host +
            "/api/stream/" +
            r.id +
            "?after=" +
            latest.current.intervals.length,
        );
        socket.onmessage = (e) => {
          const msg = JSON.parse(e.data);
          if (!active || msg.status) return;
          if (msg.offset !== latest.current.intervals.length) {
            E("Sample gap. Reconnect to reload the recorded stream.");
            return;
          }
          const prev = latest.current;
          watchdog();
          latest.current = {
            elapsed: msg.elapsed,
            events: prev.events.concat(msg.events),
            intervals: prev.intervals.concat(msg.intervals),
            observations: prev.observations.concat(msg.observations),
            partial: true,
          };
          A(latest.current);
          T(msg.elapsed);
          E("");
        };
        socket.onclose = () => {
          if (active) {
            E("Reconnecting to live stream…");
            timer = window.setTimeout(connect, 1200);
          }
        };
      };
      connect();
    } else if (r.status == "complete") {
      request("runs/" + r.id)
        .then((d) => {
          if (active) {
            A(d);
            E("");
            T(wasLive.current ? d.elapsed : Math.min(8.44, d.elapsed * 0.6));
          }
        })
        .catch((e) => E(String(e)));
    }
    return () => {
      active = false;
      socket?.close();
      clearTimeout(timer);
      clearTimeout(stale);
    };
  }, [r.id, r.status]);
  useEffect(() => {
    if (!play) return;
    const start = performance.now(),
      base = t;
    let h: number;
    function frame(now: number) {
      const v = base + ((now - start) * Number(rate)) / 1000;
      T(Math.min(v, data.elapsed));
      if (v >= data.elapsed) P(false);
      else h = requestAnimationFrame(frame);
    }
    h = requestAnimationFrame(frame);
    return () => cancelAnimationFrame(h);
  }, [play, rate, data.elapsed]);
  const times = useMemo(() => {
    let sum = 0;
    return data.intervals.map((v) => (sum += v));
  }, [data.intervals]);
  const idx = times.findIndex((v) => v > t * 1e9);
  const series = data.intervals.slice(0, idx < 0 ? times.length : idx);
  const events = useMemo(
    () => data.events.filter((e) => e.detector == "all" || e.detector == det),
    [data, det],
  );
  const visible = events.filter((e) => e.t <= Math.round(t * 1e9));
  const filtered = visible
    .filter((e) => filter == "all" || colors[e.kind] == filter)
    .reverse();
  const count = (kind: string) =>
    visible.filter((e) => colors[e.kind] == kind).length;
  const verified = visible.filter(
    (e) => e.kind == "verified" || e.kind == "resolved",
  ).length;
  const parcel = Math.min(Math.floor(t) + 1, r.duration),
    phase = (Math.round(t * 1e9) - (parcel - 1) * 1e9) / 1e9;
  const seen = data.observations.filter(
    (e) => e[0] <= Math.round(t * 1e9) && e[1] == parcel,
  );
  const positions = seen.filter((e) => e[2] == "position");
  const pos = positions.at(-1),
    prev = positions.at(-2);
  const timed = det == "D2" || det == "D4";
  const expected = prev && pos ? (timed ? (pos[0] - prev[0]) / 1e6 : 10) : null;
  const measured = prev && pos ? pos[3] - prev[3] : null;
  const sort = seen.find((e) => e[2] == "sort"),
    sensor = seen.find((e) => e[2] == "bin");
  const inspect = phase >= 0.8;
  const evidence = inspect
    ? [
        ["Sorter report", sort ? "Bin " + sort[4] : "Pending"],
        ["Bin sensor", sensor ? "Bin " + sensor[4] : "Pending"],
        [
          "Agreement",
          !sensor
            ? "Unverified"
            : sort?.[4] === sensor[4]
              ? "Match"
              : "Conflict",
        ],
      ]
    : [
        [
          "Expected motion",
          expected == null ? "—" : expected.toFixed(3) + " mm",
        ],
        [
          "Reported motion",
          measured == null ? "—" : measured.toFixed(3) + " mm",
        ],
        [
          "Absolute error",
          measured == null || expected == null
            ? "—"
            : Math.abs(measured - expected).toFixed(3) + " mm",
        ],
      ];
  const jumps = events.filter((e) => e.kind != "verified");
  const goto = (v: number) => {
    P(false);
    T(v);
    choose(null);
  };
  const target = "ABBA"[(parcel - 1) % 4];
  const ready = data.elapsed > 0;
  const failed = ["invalid", "interrupted"].includes(r.status);
  if (failed || (!ready && !live))
    return (
      <div className="card pending">
        <Activity size={36} />
        <h2>
          {r.status == "queued"
            ? "Waiting for the worker"
            : failed
              ? "Run needs attention"
              : "Preparing observations…"}
        </h2>
        <p>{err || r.note || "This view will update automatically."}</p>
      </div>
    );
  return (
    <>
      <div className="metrics">
        {[
          [
            "Scan interval",
            ((series.at(-1) || 0) / 1e6).toFixed(3),
            "ms",
            Activity,
            "violet",
          ],
          ["Parcels verified", verified, "", ShieldCheck, "teal"],
          ["Integrity alerts", count("red"), "", ShieldAlert, "red"],
          ["Warnings issued", count("gold"), "", AlertTriangle, "gold"],
        ].map(([name, v, unit, Icon, color]: any) => (
          <div key={name} className="card metric">
            <div className={"glyph " + color}>
              <Icon />
            </div>
            <div>
              <span>{name}</span>
              <strong>
                {v} <small>{unit}</small>
              </strong>
            </div>
          </div>
        ))}
      </div>
      {err && <div className="error">{err}</div>}
      <div className="workspace">
        <div className="left">
          <section className="card station">
            <div className="line inset">
              <h3>Conveyor twin</h3>
              <div className="row">
                <span className={"tag " + (live ? "teal" : "violet")}>
                  {live ? <Radio /> : <History />}
                  {live ? "Live" : "Replay"}
                </span>
                <span className="mini">{models[r.model]}</span>
              </div>
            </div>
            <div className="scene">
              <Twin
                parcel={parcel}
                phase={phase}
                bin={target}
                observed={sensor?.[4]}
              />
              <div className="overlay">
                <span>
                  <i />
                  LINE 01
                </span>
                <span>1.00 m/s</span>
              </div>
              <div className="lower">
                SIMULATED ·{" "}
                {phase >= 0.8
                  ? "SORT ZONE"
                  : pos
                    ? pos[3].toFixed(1) + " mm"
                    : "ENTRY"}
              </div>
            </div>
            <div className="evidence">
              {evidence.map(([label, value]) => (
                <div key={label}>
                  <small>{label}</small>
                  <code className={value == "Conflict" ? "red" : ""}>
                    {value}
                  </code>
                </div>
              ))}
            </div>
            <div className="player">
              <div className="track">
                {jumps.map((e, i) => (
                  <i
                    key={i}
                    style={{ left: (e.t / 1e9 / r.duration) * 100 + "%" }}
                    className={colors[e.kind]}
                  />
                ))}
                <input
                  aria-label="Replay position"
                  type="range"
                  min="0"
                  max={r.duration}
                  step=".001"
                  value={t}
                  onChange={(e) => goto(+e.target.value)}
                  disabled={live}
                  style={{
                    background: `linear-gradient(to right,#7054dc ${(t / r.duration) * 100}%,#e4e6ee 0%)`,
                  }}
                />
              </div>
              <div className="line">
                <div className="row controls">
                  <button
                    className="icon"
                    title="Restart"
                    disabled={live}
                    onClick={() => goto(0)}
                  >
                    <SkipBack />
                  </button>
                  <button
                    className="circle"
                    title={play ? "Pause" : "Play"}
                    disabled={live}
                    onClick={() => {
                      if (t >= data.elapsed) T(0);
                      P(!play);
                      choose(null);
                    }}
                  >
                    {play ? <Pause /> : <Play />}
                  </button>
                  <strong>{time(t)}</strong>
                  <span>/ {time(r.duration)}</span>
                </div>
                {!live ? (
                  <div className="row">
                    <button
                      className="subtle jump"
                      onClick={() => {
                        const e = jumps.find((e) => e.t / 1e9 > t + 0.001);
                        if (e) {
                          goto(e.t / 1e9);
                          choose(e);
                        }
                      }}
                      disabled={!jumps.some((e) => e.t / 1e9 > t + 0.001)}
                    >
                      Next event <ChevronRight />
                    </button>
                    <Select
                      opts={{
                        "0.25": "0.25×",
                        "0.5": "0.5×",
                        "1": "1×",
                        "2": "2×",
                      }}
                      value={rate}
                      set={R}
                      label="Playback speed"
                    />
                  </div>
                ) : (
                  <span className="mini">Recording</span>
                )}
              </div>
            </div>
          </section>
          <Timing series={series} />
        </div>
        <section className="card feed">
          <div className="line inset">
            <h3>
              Event log <span className="counter">{filtered.length}</span>
            </h3>
            <Select
              opts={{
                all: "All events",
                red: "Alerts",
                gold: "Warnings",
                teal: "Clear",
              }}
              label="Filter events"
              value={filter}
              set={F}
            />
          </div>
          <div className="feedDet">
            <ShieldCheck size={17} />
            <Select
              label="Detector"
              value={det}
              set={(s) => {
                setDet(s);
                choose(null);
              }}
              opts={detectors}
            />
            <span>·</span>
            <span>{det}</span>
          </div>
          {selected && (
            <div className="detail">
              <div className="line">
                <b>Parcel #{selected.parcel}</b>
                <button
                  className="icon"
                  onClick={() => choose(null)}
                  aria-label="Close details"
                >
                  <X />
                </button>
              </div>
              <p>
                {selected.reason}
                {selected.value != null
                  ? " · " +
                    selected.value.toFixed(3) +
                    " mm exceeded " +
                    selected.limit?.toFixed(3) +
                    " mm."
                  : ""}
                {selected.rolling_mm != null &&
                  ` Rolling error ${selected.rolling_mm.toFixed(3)} mm exceeded ${selected.rolling_limit_mm?.toFixed(3)} mm.`}
              </p>
              <small>
                {selected.detector == "all"
                  ? "Independent bin sensor"
                  : selected.detector + " · Motion check"}{" "}
                at {time(selected.t / 1e9)}
                {selected.observation_seq &&
                  ` · Observation ${selected.observation_seq}`}
              </small>
            </div>
          )}
          <div className="logs">
            {!filtered.length && (
              <p className="muted">No matching events yet.</p>
            )}
            {filtered.map((e, i) => {
              const type = colors[e.kind];
              const Icon =
                type == "red"
                  ? CircleAlert
                  : type == "gold"
                    ? AlertTriangle
                    : CircleCheck;
              return (
                <button
                  className={"event " + (selected === e ? "chosen" : "")}
                  key={e.t + "-" + i}
                  onClick={() => {
                    if (!live) goto(e.t / 1e9);
                    choose(e);
                  }}
                >
                  <Icon className={type} size={18} />
                  <div>
                    <b>{titles[e.kind]}</b>
                    <small>
                      #{String(e.parcel).padStart(3, "0")} · {e.reason}
                    </small>
                  </div>
                  <time>{time(e.t / 1e9)}</time>
                </button>
              );
            })}
          </div>
          <div className="feedBottom">
            {live
              ? "Inspect an event for details"
              : "Select an event to inspect its timestamp"}
          </div>
        </section>
      </div>
    </>
  );
}
function Queue({
  runs,
  open,
  refresh,
}: {
  runs: Run[];
  open: (id: string) => void;
  refresh: () => void;
}) {
  const [status, S] = useState("all"),
    [q, Q] = useState(""),
    [n, N] = useState(16);
  const rows = runs.filter(
    (r) =>
      (status == "all" || status == r.status) &&
      [r.id, r.batch, scenarios[r.scenario], models[r.model]]
        .join(" ")
        .toLowerCase()
        .includes(q.toLowerCase()),
  );
  const counts = statuses.map((s) => runs.filter((r) => r.status == s).length);
  return (
    <section className="card table">
      <div className="line inset">
        <h3>
          {counts[2]} completed · {counts[0]} active · {counts[1]} queued
        </h3>
        <div className="row">
          <input
            type="search"
            placeholder="Search runs or batches"
            value={q}
            onChange={(e) => Q(e.target.value)}
          />
          <Select
            label="Status"
            value={status}
            set={S}
            opts={Object.fromEntries(
              ["all", ...statuses].map((k) => [
                k,
                k == "all" ? "All statuses" : k,
              ]),
            )}
          />
        </div>
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              {[
                "Run",
                "Batch",
                "Scenario",
                "Timing",
                "Duration",
                "Status",
                "Action",
              ].map((k) => (
                <th key={k}>{k}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, n).map((r) => (
              <tr key={r.id}>
                <td>
                  <code>{short(r.id)}</code>
                </td>
                <td>
                  <button
                    className="subtle"
                    title="Filter batch"
                    onClick={() => Q(r.batch)}
                  >
                    {short(r.batch)}
                  </button>
                </td>
                <td>{scenarios[r.scenario]}</td>
                <td>{models[r.model]}</td>
                <td>{r.duration}s</td>
                <td>
                  <span
                    className={
                      "tag " +
                      (r.status == "complete"
                        ? "teal"
                        : r.status == "running"
                          ? "violet"
                          : r.note
                            ? "red"
                            : "gold")
                    }
                  >
                    {r.status}
                  </span>
                  {r.note && <small>{r.note}</small>}
                </td>
                <td>
                  {r.note ? (
                    <button
                      className="subtle"
                      onClick={async () => {
                        await request("retry/" + r.batch, {});
                        refresh();
                      }}
                    >
                      Resume batch <RotateCcw />
                    </button>
                  ) : (
                    <button className="subtle" onClick={() => open(r.id)}>
                      Open <ArrowUpRight />
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="line inset">
        <small>
          Showing {Math.min(n, rows.length)} of {rows.length} runs
        </small>
        {rows.length > n && (
          <button className="secondary" onClick={() => N(n + 24)}>
            Show more
          </button>
        )}
      </div>
    </section>
  );
}
type ResultRow = {
  batch: string;
  detector: string;
  model: string;
  scenario: string;
  mode: string;
  clean: number;
  incidents: number;
  detected: number;
  missed: number;
  warnings: number;
  motion: number;
  destination: number;
  alerts: number;
  delay_ms: number | null;
  false: number;
};
function Research({ runs }: { runs: Run[] }) {
  const [data, A] = useState<ResultRow[]>([]),
    [d, D] = useState("D4"),
    [s, S] = useState("all"),
    [batch, B] = useState("");
  const done = runs.filter((r) => r.status == "complete").length;
  useEffect(() => {
    request("results").then(A);
  }, [done]);
  const batches = Array.from(
    new Set(
      data.filter((r) => r.mode == "study").map((r) => r.batch as string),
    ),
  );
  const selection =
    batch ||
    batches.reduce(
      (a, b) =>
        data.filter((r) => r.batch == b).length >
        data.filter((r) => r.batch == a).length
          ? b
          : a,
      "",
    );
  const rows = data.filter(
    (r) =>
      r.detector == d &&
      r.batch == selection &&
      (s == "all" || s == r.scenario),
  );
  const stats = Object.keys(models)
    .map((k) => {
      const a = rows.filter((r) => r.model == k);
      const sum = (key: keyof ResultRow) =>
        a.reduce((v, r) => v + Number(r[key]), 0);
      const delays = a.filter((r) => r.delay_ms != null);
      return {
        label: models[k],
        n: a.length,
        clean: sum("clean"),
        incidents: sum("incidents"),
        fa: (sum("false") * 1000) / sum("clean"),
        recall: (100 * sum("detected")) / sum("incidents"),
        delay: sum("delay_ms") / delays.length,
        warnings: sum("warnings"),
        motion: sum("motion"),
        destination: sum("destination"),
        precision: (100 * sum("detected")) / sum("alerts"),
        missed: sum("missed"),
      };
    })
    .filter((r) => r.n);
  const max = Math.max(1, ...stats.map((r) => r.fa));
  const fmt = (x: number, unit = "") =>
    Number.isFinite(x) ? x.toFixed(2) + unit : "—";
  return (
    <>
      <section className="card table">
        <div className="line inset">
          <h3>Model comparison</h3>
          <div className="row wrap">
            <Select
              label="Batch"
              opts={Object.fromEntries(
                batches.map((k) => [k, "Batch " + short(k)]),
              )}
              value={selection}
              set={B}
            />
            <Select
              opts={{ all: "All scenarios", ...scenarios }}
              label="Scenario"
              value={s}
              set={S}
            />
            <Select opts={detectors} label="Detector" value={d} set={D} />
          </div>
        </div>
        {!stats.length ? (
          <p className="muted">
            No completed research runs for this selection. Start an experiment
            using recorded timing.
          </p>
        ) : (
          <>
            <div className="chart">
              <strong>False alarms per 1,000 normal parcels</strong>
              {stats.map((r) => (
                <div key={r.label} className="bar">
                  <span>{r.label}</span>
                  <div>
                    <i
                      style={{
                        width: (r.fa * 100) / max + "%",
                        background:
                          r.label == models.reference ? "#14947e" : "",
                      }}
                    />
                  </div>
                  <b>{fmt(r.fa)}</b>
                </div>
              ))}
            </div>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    {[
                      "Timing model",
                      "Runs",
                      "Normal parcels",
                      "Incidents",
                      "Recall",
                      "Missed",
                      "Precision",
                      "Delay¹",
                      "Motion alerts",
                      "Bin alerts",
                      "Warnings",
                    ].map((k) => (
                      <th key={k}>{k}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {stats.map((r) => (
                    <tr key={r.label}>
                      <td>{r.label}</td>
                      <td>{r.n}</td>
                      <td>{r.clean}</td>
                      <td>{r.incidents}</td>
                      <td>{fmt(r.recall, "%")}</td>
                      <td>{r.missed}</td>
                      <td>{fmt(r.precision, "%")}</td>
                      <td>{fmt(r.delay, " ms")}</td>
                      <td>{r.motion}</td>
                      <td>{r.destination}</td>
                      <td>{r.warnings}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="muted">
              ¹ Mean of run medians for detected incidents. A dash means the
              metric is undefined. Only complete runs are included.
            </p>
          </>
        )}
      </section>
      <section className="card inset note">
        <h3>How to read these results</h3>
        <p>
          The measured reference uses reserved timing records from the
          ClassicLadder thread. Every conveyor reading is simulated. The hybrid
          detector checks elapsed time, sustained motion errors and independent
          bin reports. Missing confirmations count separately from integrity
          alerts.
        </p>
      </section>
    </>
  );
}
function App() {
  const [page, G] = useState(
      window.location.hash === "#simulator"
        ? "Simulator"
        : window.location.hash === "#multiplc"
          ? "Multi-PLC"
          : "Monitor",
    ),
    [modal, M] = useState(false),
    [runs, A] = useState<Run[]>([]),
    [id, I] = useState(""),
    [det, D] = useState("D4"),
    [err, E] = useState(""),
    [loaded, L] = useState(false);
  const [opened, setOpened] = useState(page === "Simulator");
  useEffect(() => {
    const route = () => {
      if (location.hash === "#simulator") G("Simulator");
      else if (location.hash === "#multiplc") G("Multi-PLC");
    };
    window.addEventListener("hashchange", route);
    return () => window.removeEventListener("hashchange", route);
  }, []);
  useEffect(() => {
    if (page === "Simulator") setOpened(true);
    else if (page !== "Multi-PLC" && (location.hash === "#simulator" || location.hash === "#multiplc"))
      history.replaceState(null, "", location.pathname);
  }, [page]);
  const update = () =>
    request("runs")
      .then((rs) => {
        A(rs);
        E("");
        L(true);
      })
      .catch(() => E("Disconnected from the local API. Retrying…"));
  useEffect(() => {
    update();
    const h = setInterval(update, 2500);
    return () => clearInterval(h);
  }, []);
  const current =
    runs.find((r) => r.id == id) ||
    runs.find((r) => r.status == "running" && r.mode == "live") ||
    runs.find((r) => r.mode == "demo" && r.status == "complete") ||
    runs.find((r) => r.status == "complete") ||
    runs[0];
  const open = (key: string) => {
    I(key);
    G("Monitor");
  };
  const activity = runs.filter(
    (r) => r.status == "running" || r.status == "queued",
  ).length;
  return (
    <>
      <header>
        <div className="top">
          <div className="brand">
            <svg viewBox="0 0 36 36" width="35" height="35">
              <rect width="36" height="36" rx="10" fill="#6c54de" />
              <path
                d="M27 11A11 11 0 1 0 27 25"
                fill="none"
                stroke="#fff"
                strokeWidth="3.6"
                strokeLinecap="round"
              />
              <path
                d="M13 18h4l2-5 3 10 2-5h6"
                fill="none"
                stroke="#fff"
                strokeWidth="2.2"
                strokeLinejoin="round"
              />
            </svg>
            Chrono<span>PLC</span>
          </div>
          <nav>
            {["Monitor", "Experiments", "Research", "PLC lab", "Simulator", "Multi-PLC"].map(
              (p, i) => {
                const Icon = [
                  Monitor,
                  FlaskConical,
                  ChartNoAxesColumn,
                  Layers,
                  CircuitBoard,
                  Cpu,
                ][i];
                return (
                  <button
                    key={p}
                    className={page === p ? "current" : ""}
                    onClick={() => {
                      G(p);
                      window.history.replaceState(
                        null,
                        "",
                        p === "Simulator"
                          ? "#simulator"
                          : p === "Multi-PLC"
                            ? "#multiplc"
                            : location.pathname,
                      );
                    }}
                  >
                    <Icon />
                    {p}
                    {i === 1 && activity > 0 && (
                      <b className="counter">{activity}</b>
                    )}
                  </button>
                );
              },
            )}
          </nav>
          <div className="row">
            <div className="local">
              <i style={err ? { background: "#d48b18" } : {}} />
              {err ? "Offline" : "Local API"}
            </div>
            <button className="primary" onClick={() => M(true)}>
              <Plus size={17} />
              New experiment
            </button>
          </div>
        </div>
      </header>
      <main>
        <div className="heading">
          <div>
            <h1>
              {page == "Monitor"
                ? "Conveyor monitor"
                : page == "Experiments"
                  ? "Experiments"
                  : page == "PLC lab"
                    ? "PLC integrity lab"
                    : page === "Simulator"
                      ? "PLC simulator"
                      : page === "Multi-PLC"
                        ? "Multi-PLC benchmark"
                        : "Research results"}
            </h1>
            <p>
              {page == "Monitor"
                ? "Inspect process telemetry and intrusion detection events."
                : page == "Experiments"
                  ? "Track the background queue and reopen saved runs."
                  : page == "PLC lab"
                    ? "Inspect the sorter circuit and simulate faults on recorded PLC scans."
                    : page === "Simulator"
                      ? "Wire modules, program the controller and test live faults in a virtual circuit."
                      : page === "Multi-PLC"
                        ? "Compare real PLC runtimes side by side under one unified IDS framework."
                        : "Compare detector performance across simulated timing models."}
            </p>
          </div>
          {page == "Monitor" && current && (
            <div className="pick">
              <Database size={16} />
              <Select
                opts={Object.fromEntries(runs.map((r) => [r.id, runTitle(r)]))}
                label="Select run"
                value={current.id}
                set={I}
              />
            </div>
          )}
          {page == "Research" && (
            <a className="secondary" href="/api/summary.csv">
              <Download />
              Export all results
            </a>
          )}
        </div>
        {err && <div className="error">{err}</div>}
        {opened && (
          <div hidden={page !== "Simulator"}>
            <Simulator />
          </div>
        )}
        {page === "Simulator" ? null : page == "Monitor" ? (
          current ? (
            <MonitorView
              key={current.id + "-" + current.attempt}
              r={current}
              det={det}
              setDet={D}
            />
          ) : (
            <div className="card pending">
              <Layers />
              <h2>
                {loaded
                  ? "Start your first experiment"
                  : "Opening the run library…"}
              </h2>
              {loaded && (
                <button className="primary" onClick={() => M(true)}>
                  Configure experiment <ArrowRight />
                </button>
              )}
            </div>
          )
        ) : page == "Experiments" ? (
          <Queue runs={runs} refresh={update} open={open} />
        ) : page == "PLC lab" ? (
          <Lab />
        ) : page == "Multi-PLC" ? (
          <MultiPLC />
        ) : (
          <Research runs={runs} />
        )}
      </main>
      {modal && (
        <Modal
          close={() => M(false)}
          start={async (key, batch) => {
            M(false);
            await update();
            if (batch) G("Experiments");
            else open(key);
          }}
        />
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
