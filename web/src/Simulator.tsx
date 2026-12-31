import { useEffect, useRef, useState } from "react";
import {
  Play,
  Pause,
  StepForward,
  RotateCcw,
  Download,
  Upload,
  Undo2,
  Redo2,
  Cpu,
  Lightbulb,
  Timer,
  ToggleLeft,
  ScanLine,
  GitBranch,
  Waypoints,
  Plus,
  Minus,
  Trash2,
  Cable,
  Activity,
  Unplug,
  Check,
  AlertTriangle,
} from "lucide-react";
import Twin from "./Twin";
import Ladder from "./Ladder";
import {
  specs,
  starter,
  unit,
  validate,
  key,
  anomalies,
  type Fault,
  type ModuleKind,
  type Project,
  type State,
  type Unit,
  type Wire,
} from "./circuit";
import "./simulator.css";
const icons = {
  toggle: ToggleLeft,
  plc: Cpu,
  sensors: ScanLine,
  clock: Timer,
  drive: GitBranch,
  lamp: Lightbulb,
  relay: Waypoints,
};
const storageKey = "chronoplc.workbench.v1";
function restore() {
  try {
    const value = localStorage.getItem(storageKey);
    if (value) return validate(JSON.parse(value));
  } catch {}
  return starter();
}
const W = 168;
const height = (u: Unit) =>
  60 + Math.max(specs[u.kind].inputs.length, specs[u.kind].outputs.length) * 28;
function endPoint(units: Unit[], port: string, output: boolean) {
  const [id, p] = port.split("."),
    u = units.find((a) => a.id === id)!;
  const pins: readonly string[] = output
    ? specs[u.kind].outputs
    : specs[u.kind].inputs;
  return [u.x + (output ? W : 0), u.y + 57 + pins.indexOf(p) * 28];
}
function download(name: string, body: unknown) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(body, null, 2)], { type: "application/json" }),
  );
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
const blank: Project = { version: 1, units: [], wires: [], timing: "fixed" };
function Probe({ samples }: { samples: string }) {
  const path = (level: (v: string) => boolean) =>
    [...samples]
      .map(
        (v, i) =>
          (i === 0 ? "M" + (160 - samples.length) * 3 + " " : "V") +
          (level(v) ? 3 : 19) +
          "h3",
      )
      .join(" ");
  return (
    <div className="probe">
      {["Source", "Input"].map((label, i) => (
        <div key={label}>
          <span>{label}</span>
          <svg
            viewBox="0 0 480 22"
            preserveAspectRatio="none"
            role="img"
            aria-label={label + " sampled logic levels"}
          >
            <path
              d={path((v) => (i ? v === "1" : v !== "0"))}
              stroke={i ? "#27c5a1" : "#a995ff"}
              strokeWidth="2"
              fill="none"
              vectorEffect="non-scaling-stroke"
            />
          </svg>
          <code>
            {!samples
              ? "–"
              : Number(i ? samples.endsWith("1") : !samples.endsWith("0"))}
          </code>
        </div>
      ))}
      <small>
        Last {samples.length} scans · Sampled at the receiving module
      </small>
    </div>
  );
}
export default function Simulator() {
  const [project, change] = useState(restore);
  const [history, past] = useState<Project[]>([]),
    [future, ahead] = useState<Project[]>([]);
  const [selected, choose] = useState(""),
    [wire, inspect] = useState(""),
    [port, start] = useState("");
  const [view, show] = useState("Wiring"),
    [notice, tell] = useState(""),
    [extra, expand] = useState(false);
  const [zoom, scale] = useState(1),
    [status, frame] = useState<{
      state: State;
      playing: boolean;
      speed: number;
    }>();
  const [draft, setDraft] = useState(false);
  const [cpuId, focus] = useState(""),
    [tab, side] = useState("Faults");
  const worker = useRef<Worker | null>(null),
    area = useRef<HTMLDivElement>(null),
    file = useRef<HTMLInputElement>(null);
  const drag = useRef<{
    unit: Unit;
    x: number;
    y: number;
    base: Project;
  } | null>(null);
  const send = (action: string, params: object = {}) =>
    worker.current?.postMessage({ action, ...params });
  useEffect(() => {
    const w = new Worker(new URL("./simulator.worker.ts", import.meta.url), {
      type: "module",
    });
    worker.current = w;
    w.onmessage = (e) => frame(e.data);
    w.onerror = () =>
      tell("Simulation worker stopped. Reload the page to restart.");
    send("init", { project });
    return () => w.terminate();
  }, []);
  useEffect(() => {
    const box = area.current!;
    const observer = new ResizeObserver(() => {
      if (box.clientWidth > 0)
        scale(Math.min(1, Math.max(0.55, (box.clientWidth - 3) / 864)));
    });
    observer.observe(box);
    return () => observer.disconnect();
  }, []);
  const { units, wires } = project;
  const cpus = units.filter((u) => u.kind === "plc"),
    cpu = cpus.find((u) => u.id === cpuId) || cpus[0];
  const device = units.find((u) => u.id === selected),
    cable = wires.find((w) => w.to === wire);
  const s = status?.state;
  function install(p: Project, restart = true) {
    change(p);
    tell("");
    inspect("");
    start("");
    if (restart) {
      send("init", { project: p });
      setDraft(false);
    }
    try {
      localStorage.setItem(storageKey, JSON.stringify(p));
    } catch {
      tell("Browser storage unavailable. Export the project to keep it.");
    }
  }
  function update(p: Project, restart = true, base = project) {
    try {
      const checked = validate(p);
      past([...history.slice(-39), base]);
      ahead([]);
      install(checked, restart);
    } catch (e) {
      tell((e as Error).message);
    }
  }
  function replace(u: Unit, restart = true) {
    update(
      { ...project, units: units.map((x) => (x.id === u.id ? u : x)) },
      restart,
    );
  }
  function patch(p: Project) {
    if (draft) return tell("Apply or discard your ladder draft first.");
    if (
      !window.confirm(
        "Replace the current workspace? You can undo this change.",
      )
    )
      return;
    choose("");
    focus("");
    show("Wiring");
    update(p);
  }
  function add(kind: ModuleKind) {
    const id =
      "u" +
      Array.from({ length: 25 }, (_, i) => i + 1).find(
        (i) => !units.some((u) => u.id === "u" + i),
      );
    const spec = specs[kind];
    const u = unit(kind, id, 35, 25, spec.title + " " + id.slice(1));
    outer: for (let y = 25; y < 1550; y += 38)
      for (let x = 35; x < 800; x += 217) {
        if (
          !units.some(
            (o) =>
              x < o.x + W + 24 &&
              x + W + 24 > o.x &&
              y < o.y + height(o) + 20 &&
              y + height(u) + 20 > o.y,
          )
        ) {
          u.x = x;
          u.y = y;
          break outer;
        }
      }
    update({ ...project, units: [...units, u] });
    choose(id);
    if (kind === "plc") focus(id);
    requestAnimationFrame(() =>
      area.current?.scrollTo({
        left: Math.max(0, u.x * zoom - 180),
        top: Math.max(0, u.y * zoom - 90),
        behavior: "smooth",
      }),
    );
  }
  const out = (p: string) =>
    units.some((u) => specs[u.kind].outputs.some((a) => key(u.id, a) === p));
  function pin(p: string) {
    tell("");
    inspect("");
    if (p === port) {
      start("");
      return;
    }
    if (!port) {
      start(p);
      return;
    }
    if (out(port) === out(p))
      return tell(
        "Choose the opposite pin type. Click the selected pin to cancel.",
      );
    const [from, to] = out(port) ? [port, p] : [p, port];
    if (wires.some((w) => w.to === to)) {
      tell(
        "That input already has a wire. Select its cable to disconnect it first.",
      );
      return;
    }
    update({ ...project, wires: [...wires, { from, to }] });
  }
  function remove(w: Wire) {
    update({ ...project, wires: wires.filter((x) => x !== w) });
  }
  function finish() {
    const old = drag.current;
    drag.current = null;
    if (old && old.base !== project) update(project, false, old.base);
  }
  const width = Math.max(864, ...units.map((u) => u.x + W + 22));
  const h = Math.max(410, ...units.map((u) => u.y + height(u) + 26));
  const name = (a: string) =>
    units.find((u) => u.id === a.split(".")[0])?.name + " · " + a.split(".")[1];
  const alerts = s?.events.filter(
    (e) => !["Operator", "Sorter", "Cleared"].includes(e.layer),
  );
  const active = s
    ? Object.keys(s.faults).length + Object.keys(s.broken).length
    : 0;
  return (
    <section className="sim">
      <div className="card simbar">
        <button
          className="primary"
          disabled={!status || draft}
          onClick={() => send(status?.playing ? "pause" : "play")}
        >
          {status?.playing ? (
            <>
              <Pause />
              Pause
            </>
          ) : (
            <>
              <Play />
              Run
            </>
          )}
        </button>
        <button disabled={draft} onClick={() => send("step")}>
          <StepForward /> Step
        </button>
        <button
          onClick={() => send("init", { project })}
          title="Clear simulation state and keep the design"
        >
          <RotateCcw /> Reset
        </button>
        <select
          aria-label="Simulation speed"
          value={status?.speed || 1}
          onChange={(e) => send("speed", { speed: +e.target.value })}
        >
          {[0.1, 0.25, 0.5, 1, 2, 4].map((v) => (
            <option key={v} value={v}>
              {v}×
            </option>
          ))}
        </select>
        <select
          aria-label="Scan clock"
          disabled={draft}
          value={project.timing}
          onChange={(e) =>
            update({ ...project, timing: e.target.value as Project["timing"] })
          }
        >
          <option value="recorded">Measured intervals</option>
          <option value="fixed">Fixed 10 ms</option>
        </select>
        <span className="spacer" />
        <code className="simread">
          #{s?.scan || 0} · {((s?.ms || 0) / 1000).toFixed(3)} s
        </code>
        <button onClick={() => file.current?.click()} disabled={draft}>
          <Upload />
          Open
        </button>
        <input
          hidden
          type="file"
          ref={file}
          accept=".json"
          onChange={async (e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (!f) return;
            try {
              if (f.size > 65536) throw Error("File size limit is 64 KiB.");
              patch(validate(JSON.parse(await f.text())));
            } catch (err) {
              tell("Cannot open project. " + (err as Error).message);
            }
          }}
        />
        <button onClick={() => download("circuit.json", project)}>
          <Download />
          Save
        </button>
      </div>
      {notice && (
        <div className="simnotice" role="alert">
          {notice}
          <button onClick={() => tell("")}>Dismiss</button>
        </div>
      )}
      <div className="simgrid">
        <div className="card bench">
          <div className="flexbar simtabs">
            {["Wiring", "Ladder logic", "Events"].map((a) => (
              <button
                key={a}
                className={view === a ? "sel" : ""}
                onClick={() => {
                  show(a);
                  tell("");
                  start("");
                }}
              >
                {a}
                {a === "Events" && !!alerts?.length && (
                  <span className="simcount">{alerts.length}</span>
                )}
              </button>
            ))}
            <span className="spacer" />
            <button
              title="Undo edit"
              disabled={!history.length || draft}
              onClick={() => {
                ahead([project, ...future]);
                past(history.slice(0, -1));
                install(history.at(-1)!);
              }}
            >
              <Undo2 />
            </button>
            <button
              title="Redo edit"
              disabled={!future.length || draft}
              onClick={() => {
                past([...history, project]);
                ahead(future.slice(1));
                install(future[0]);
              }}
            >
              <Redo2 />
            </button>
          </div>
          <div hidden={view !== "Wiring"}>
            <div className="flexbar palette">
              <button
                className="secondary"
                disabled={draft}
                onClick={() => expand(!extra)}
              >
                <Plus />
                Add module
              </button>
              <button onClick={() => patch(blank)} disabled={draft}>
                Blank
              </button>
              <button onClick={() => patch(starter())} disabled={draft}>
                Load sorter
              </button>
              <span className="spacer" />
              <button
                title="Zoom out"
                onClick={() => scale(Math.max(0.4, zoom - 0.1))}
              >
                <Minus />
              </button>
              <button
                title="Fit to width"
                onClick={() =>
                  scale(
                    Math.min(
                      1.4,
                      ((area.current?.clientWidth || 868) - 2) / width,
                    ),
                  )
                }
              >
                {Math.round(zoom * 100)}%
              </button>
              <button
                title="Zoom in"
                onClick={() => scale(Math.min(1.8, zoom + 0.1))}
              >
                <Plus />
              </button>
            </div>
            {extra && (
              <div className="palette tray flexbar">
                {(Object.keys(specs) as ModuleKind[]).map((k) => {
                  const Icon = icons[k];
                  return (
                    <button
                      key={k}
                      disabled={
                        draft ||
                        units.length >= 24 ||
                        (["drive", "sensors"].includes(k) &&
                          units.some((u) => u.kind === k))
                      }
                      onClick={() => add(k)}
                    >
                      <Icon />
                      {specs[k].title}
                    </button>
                  );
                })}
              </div>
            )}
            {draft && (
              <div className="simnotice">
                Apply or discard your ladder draft to edit wiring or start a
                run.
              </div>
            )}
            <div
              className="diagram"
              ref={area}
              onClick={() => {
                start("");
                inspect("");
                choose("");
              }}
              onPointerMove={(e) => {
                const d = drag.current;
                if (!d) return;
                const x = Math.round(
                  Math.max(
                    12,
                    Math.min(2200, d.unit.x + (e.clientX - d.x) / zoom),
                  ),
                );
                const y = Math.round(
                  Math.max(
                    12,
                    Math.min(1600, d.unit.y + (e.clientY - d.y) / zoom),
                  ),
                );
                change({
                  ...project,
                  units: units.map((u) =>
                    u.id === d.unit.id ? { ...u, x, y } : u,
                  ),
                });
              }}
              onPointerUp={finish}
              onPointerCancel={finish}
            >
              <div
                style={{
                  width: width * zoom,
                  height: h * zoom,
                  overflow: "hidden",
                }}
              >
                <div
                  className="drawing"
                  style={{ width, height: h, transform: "scale(" + zoom + ")" }}
                >
                  <svg width={width} height={h}>
                    {wires.map((w) => {
                      const [x, y] = endPoint(units, w.from, true),
                        [z, t] = endPoint(units, w.to, false),
                        bend = Math.max(55, Math.abs(z - x) * 0.55);
                      const path =
                        "M" +
                        x +
                        " " +
                        y +
                        " C " +
                        (x + bend) +
                        " " +
                        y +
                        ", " +
                        (z - bend) +
                        " " +
                        t +
                        ", " +
                        z +
                        " " +
                        t;
                      return (
                        <g
                          key={w.to}
                          className={
                            "circuitwire " +
                            (s?.broken[w.to] ? "broken " : "") +
                            (wire === w.to
                              ? "picked"
                              : s?.ports[w.from]
                                ? "on"
                                : "")
                          }
                          onClick={(e) => {
                            e.stopPropagation();
                            start("");
                            inspect(w.to);
                            choose("");
                          }}
                        >
                          <title>{name(w.from) + " → " + name(w.to)}</title>
                          <path
                            d={path}
                            stroke="transparent"
                            strokeWidth="14"
                          />
                          <path className="visible" d={path} />
                        </g>
                      );
                    })}
                  </svg>
                  {units.map((u) => {
                    const Icon = icons[u.kind],
                      spec = specs[u.kind];
                    const lit = u.kind === "lamp" && s?.ports[key(u.id, "IN")];
                    return (
                      <div
                        key={u.id}
                        className={
                          "device " +
                          (selected === u.id ? "chosenDevice " : "") +
                          (lit ? "lit" : "")
                        }
                        style={{
                          left: u.x,
                          top: u.y,
                          width: W,
                          height: height(u),
                        }}
                        onClick={(e) => {
                          e.stopPropagation();
                          choose(u.id);
                          inspect("");
                          if (u.kind === "plc" && !draft) focus(u.id);
                        }}
                      >
                        <button
                          className="unitname"
                          title="Drag to move"
                          onPointerDown={(e) => {
                            e.currentTarget.setPointerCapture(e.pointerId);
                            drag.current = {
                              unit: u,
                              x: e.clientX,
                              y: e.clientY,
                              base: project,
                            };
                          }}
                        >
                          <Icon />
                          <b>{u.name}</b>
                          <small>{u.id}</small>
                        </button>
                        <div className="pinlist">
                          {[spec.inputs, spec.outputs].map((arr, j) => (
                            <div key={j}>
                              {arr.map((a) => {
                                const k = key(u.id, a);
                                return (
                                  <button
                                    key={a}
                                    className={
                                      "pin " +
                                      (j ? "out " : "") +
                                      (s?.ports[k] ? "high " : "") +
                                      (port === k ? "selectedpin" : "")
                                    }
                                    aria-label={
                                      u.id +
                                      " " +
                                      (j ? "output " : "input ") +
                                      a
                                    }
                                    title={name(k)}
                                    disabled={draft}
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      pin(k);
                                    }}
                                  >
                                    <i />
                                    {a}
                                  </button>
                                );
                              })}
                            </div>
                          ))}
                        </div>
                        {u.kind === "toggle" && (
                          <button
                            className={
                              "tog " + (s?.switches[u.id] ? "yes" : "")
                            }
                            onClick={() => send("switch", { id: u.id })}
                          >
                            {s?.switches[u.id] ? "ON" : "OFF"}
                          </button>
                        )}
                        {u.kind === "plc" && (
                          <button
                            className="chipedit"
                            disabled={draft && cpuId !== u.id}
                            onClick={() => {
                              focus(u.id);
                              show("Ladder logic");
                            }}
                          >
                            Edit rungs
                          </button>
                        )}
                      </div>
                    );
                  })}
                  {!units.length && (
                    <div className="blankhint">
                      Add a switch, PLC and lamp to build your first circuit.
                    </div>
                  )}
                </div>
              </div>
            </div>
            <div className="circuitinfo">
              {port ? (
                <>
                  <Cable /> {name(port)} → choose an{" "}
                  {out(port) ? "input" : "output"}{" "}
                  <button onClick={() => start("")}>Cancel</button>
                </>
              ) : cable ? (
                <>
                  {name(cable.from)} → {name(cable.to)}
                  <button
                    className="secondary"
                    onClick={() => send("break", { id: cable.to })}
                  >
                    {s?.broken[cable.to]
                      ? "Restore signal"
                      : "Interrupt signal"}
                  </button>
                  <button disabled={draft} onClick={() => remove(cable)}>
                    <Unplug /> Disconnect
                  </button>
                </>
              ) : device ? (
                <>
                  <b>{device.name}</b>
                  {device.kind === "toggle" && (
                    <button
                      disabled={draft}
                      onClick={() => replace({ ...device, on: !device.on })}
                    >
                      Initial state · {device.on ? "ON" : "OFF"}
                    </button>
                  )}
                  {device.kind === "plc" && (
                    <button
                      disabled={draft}
                      onClick={() => {
                        focus(device.id);
                        show("Ladder logic");
                      }}
                    >
                      Edit program
                    </button>
                  )}
                  <button
                    disabled={draft}
                    onClick={() => {
                      update({
                        ...project,
                        units: units.filter((u) => u !== device),
                        wires: wires.filter(
                          (w) =>
                            ![w.to, w.from].some((a) =>
                              a.startsWith(device.id + "."),
                            ),
                        ),
                      });
                      choose("");
                    }}
                  >
                    <Trash2 />
                    Remove module
                  </button>
                </>
              ) : (
                <>
                  <Cable /> Click an output and an input to wire them. Select a
                  cable to probe or interrupt its signal.
                </>
              )}
            </div>
            {cable && <Probe samples={s?.signals[cable.to] || ""} />}
            <details className="connections">
              <summary>
                {units.length} modules · {wires.length} wires · Connection list
              </summary>
              {wires.map((w) => (
                <div className="flexbar" key={w.to}>
                  <span>
                    {name(w.from)} → {name(w.to)}
                  </span>
                  <button
                    onClick={() => {
                      start("");
                      inspect(w.to);
                      choose("");
                    }}
                  >
                    Probe
                  </button>
                  <button disabled={draft} onClick={() => remove(w)}>
                    <Unplug />
                    Disconnect
                  </button>
                </div>
              ))}
            </details>
          </div>
          <div hidden={view !== "Ladder logic"}>
            {cpu ? (
              <>
                <div className="flexbar palette">
                  <select
                    disabled={draft}
                    aria-label="Edit PLC"
                    value={cpu.id}
                    onChange={(e) => focus(e.target.value)}
                  >
                    {cpus.map((u) => (
                      <option key={u.id} value={u.id}>
                        {u.name}
                      </option>
                    ))}
                  </select>
                  <small>Changes reset the scan clock</small>
                </div>
                <Ladder
                  key={cpu.id + cpu.code}
                  code={cpu.code}
                  cpu={s?.cpus[cpu.id]}
                  pause={() => send("pause")}
                  dirtyChanged={setDraft}
                  apply={(code) => replace({ ...cpu, code })}
                />
              </>
            ) : (
              <p className="inset">
                Add a PLC from the wiring tab to write a program.
              </p>
            )}
          </div>
          {view === "Events" && (
            <div className="simlog">
              <div className="flexbar palette">
                <b>Last 300 events</b>
                <button
                  className="secondary"
                  onClick={() =>
                    download("simulation-log.json", { project, state: s })
                  }
                >
                  <Download />
                  Export log
                </button>
              </div>
              {!s?.events.length && (
                <p className="inset">
                  Run the sorter or enable a fault to capture events.
                </p>
              )}
              {s?.events.map((e, i) => (
                <div className="simrow" key={i}>
                  <code>
                    #{e.scan} · {(e.ms / 1000).toFixed(3)} s
                  </code>
                  <b>{e.layer}</b>
                  <span>{e.message}</span>
                </div>
              ))}
            </div>
          )}
        </div>
        <aside className="card simside">
          <div className="flexbar palette">
            <b>Conveyor</b>
            <span className="spacer" />
            <span className={"runled " + (status?.playing ? "go" : "")}>
              {status?.playing ? "Running" : "Paused"}
            </span>
          </div>
          <div className="miniPlant">
            <Twin
              phase={
                s
                  ? Math.min(
                      0.998,
                      s.position < 800
                        ? s.position / 1000
                        : 0.8 + (s.position - 800) / 900,
                    )
                  : 0
              }
              parcel={s?.parcel || 1}
              bin={s?.actual || s?.route || "A"}
              observed={
                s?.position && s.position >= 960
                  ? s.faults.bin
                    ? s.actual === "A"
                      ? "B"
                      : "A"
                    : s.actual
                  : undefined
              }
            />
          </div>
          <div className="simstats">
            <span>{s?.moving ? "Moving" : "Stopped"}</span>
            <span>
              Target <b>{s?.route}</b>
            </span>
            <span>
              Sorted <b>{s?.delivered}</b>
            </span>
            <span>
              Wrong <b>{s?.wrong}</b>
            </span>
          </div>
          <div className="simhealth" data-warning={!!s?.warnings.length}>
            {s?.warnings.length ? (
              <>
                <AlertTriangle />
                {s.warnings[0]}{" "}
                {s.warnings.length > 1 ? " +" + (s.warnings.length - 1) : ""}
              </>
            ) : (
              <>
                <Check />
                {s?.scan ? "No active alerts" : "Ready for first scan"}
              </>
            )}
            <button onClick={() => show("Events")}>Log</button>
          </div>
          {!!s?.warnings.length && (
            <details className="currentFaults">
              <summary>Inspect active alerts</summary>
              {s.warnings.map((x) => (
                <p key={x}>{x}</p>
              ))}
            </details>
          )}
          <div className="segments">
            <button
              className={tab === "Faults" ? "sel" : ""}
              onClick={() => side("Faults")}
            >
              Live faults {active ? "(" + active + ")" : ""}
            </button>
            <button
              className={tab === "Watch" ? "sel" : ""}
              onClick={() => side("Watch")}
            >
              <Activity />
              Watch
            </button>
          </div>
          {tab === "Faults" ? (
            <div className="faultpad">
              <div className="flexbar">
                <select
                  aria-label="Fault target"
                  disabled={draft || !cpu}
                  value={cpu?.id || ""}
                  onChange={(e) => focus(e.target.value)}
                >
                  {cpus.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.name}
                    </option>
                  ))}
                </select>
                <button disabled={!active} onClick={() => send("clear")}>
                  Clear all
                </button>
              </div>
              <div className="faultgrid">
                {(Object.keys(anomalies) as Fault[]).map((f) => {
                  const targeted = ["logic", "coil", "heartbeat"].includes(f),
                    on = s?.faults[f];
                  return (
                    <button
                      key={f}
                      disabled={
                        !on &&
                        targeted &&
                        (!cpu || (f === "logic" && !cpu.code))
                      }
                      aria-pressed={!!on}
                      onClick={() =>
                        send("fault", { fault: f, id: targeted ? cpu?.id : "" })
                      }
                    >
                      {anomalies[f]}
                      {on && targeted ? " · " + on : ""}
                    </button>
                  );
                })}
              </div>
              <p>
                Toggle faults while running. When paused, step once to apply
                them. Faults stay active until cleared.
              </p>
            </div>
          ) : (
            <div className="watchpad">
              <div className="flexbar">
                Last interval <code>{s?.dt.toFixed(3)} ms</code>
              </div>
              {units.map((u) => (
                <div key={u.id}>
                  <b>{u.name}</b>
                  {u.kind === "plc" && (
                    <span> · HB {s?.cpus[u.id]?.count}</span>
                  )}
                  <div className="bitrow">
                    {[...specs[u.kind].inputs, ...specs[u.kind].outputs].map(
                      (p) => (
                        <span
                          key={p}
                          className={s?.ports[key(u.id, p)] ? "high" : ""}
                        >
                          {p}
                        </span>
                      ),
                    )}
                    {Object.entries(s?.cpus[u.id]?.bits || {})
                      .filter(([k]) => /^[MT]/.test(k))
                      .map(([k, v]) => (
                        <span key={k} className={v ? "high" : ""}>
                          {k}{" "}
                          {k[0] === "T"
                            ? Math.round(s!.cpus[u.id].timers[k]) + "ms"
                            : ""}
                        </span>
                      ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </aside>
      </div>
      <p className="simfoot">
        Isolated simulation · Design edits reset the run. Applied designs save
        in this browser. Save downloads the design only.
      </p>
    </section>
  );
}
