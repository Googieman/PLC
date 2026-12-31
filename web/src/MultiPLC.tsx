import { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Download,
  Pause,
  Play,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Zap,
} from "lucide-react";
import "./multiplc.css";

type TimingProfile = {
  runtime: string;
  label: string;
  architecture: string;
  mode: string;
  protocol: string;
  holdout: boolean;
  samples: number;
  median_ms: number;
  p99_ms: number;
  max_ms: number;
  jitter_ms: number;
  lag1: number | null;
  late_pct: number;
  rtt_median_ms: number | null;
  rtt_p99_ms: number | null;
};

type RuntimeInfo = {
  id: string;
  label: string;
  architecture: string;
  mode: string;
  protocol: string;
  port: number | null;
  holdout: boolean;
  role: string;
  online: boolean;
  has_trace: boolean;
  profile: TimingProfile | null;
};

type ScoreRow = {
  runtime: string;
  label?: string;
  holdout?: boolean;
  detector: string;
  fa1000: number;
  recall: number;
  precision: number;
  f1: number;
  detected: number;
  incidents: number;
  false: number;
  clean: number;
  delay_ms: number | null;
};

type TransferRow = ScoreRow & {
  cal_runtime: string;
  test_runtime: string;
};

type GateResult = {
  detector: string;
  verdict: "PASS" | "FAIL";
  passed_count: number;
  total_count: number;
  failing_runtimes: string[];
  next_action: string;
  criteria: {
    fa1000_max: number;
    recall_min: number;
    transfer_mult_max: number;
    noise_shift_fa1000_max: number;
  };
  per_plc: {
    runtime: string;
    label: string;
    holdout: boolean;
    status: "PASS" | "FAIL";
    fa1000: number;
    recall: number;
    f1: number;
    noise_fa1000: number | null;
    worst_cross_fa1000: number;
    worst_cross_src: string;
    p99_ms: number | null;
    reasons: string[];
  }[];
};

type ResultsPayload = {
  ready: boolean;
  timing_profiles: TimingProfile[];
  same_plc_scores: ScoreRow[];
  noise_shift_scores: ScoreRow[];
  transfer_matrix: TransferRow[];
  gate: GateResult | null;
  gate_d5?: GateResult | null;
};

type LaneFrame = {
  runtime: string;
  t_s: number;
  dt_ms: number;
  rtt_ms: number | null;
  heartbeat: number;
  parcel: number;
  pos_mm: number;
  present: boolean;
  gate_a: boolean;
  gate_b: boolean;
  alerts: { kind: string; parcel: number; reason: string; t_s: number }[];
  total_alerts: number;
  warnings: number;
};

type LaneHist = {
  dt: number[];
  alertIdx: number[];
  latest: LaneFrame | null;
};

const FAULTS = [
  { id: "normal", label: "Normal", safe: true },
  { id: "drift", label: "Position Drift", safe: false },
  { id: "stale", label: "Stale Sensor", safe: false },
  { id: "conflict", label: "Bin Conflict", safe: false },
  { id: "noise_shift", label: "Noise +50%", safe: false },
  { id: "net_jitter", label: "Network Delay", safe: false },
];

const SHORT_NAMES: Record<string, string> = {
  classicladder_bare: "ClassicLadder",
  openplc_podman: "OpenPLC (Podman)",
  openplc_loaded: "OpenPLC (Loaded)",
  beremiz_bare: "Beremiz (C)",
  forte_podman: "4diac FORTE",
};

const MAX_HIST = 80;

function cellColor(val: number, metric: "fa1000" | "f1") {
  if (metric === "fa1000") {
    if (val <= 15) return { bg: "#ccfbf1", fg: "#0f766e" };
    if (val <= 35) return { bg: "#dcfce7", fg: "#166534" };
    if (val <= 60) return { bg: "#fef3c7", fg: "#92400e" };
    return { bg: "#fee2e2", fg: "#b91c1c" };
  }
  if (val >= 0.85) return { bg: "#ccfbf1", fg: "#0f766e" };
  if (val >= 0.78) return { bg: "#dcfce7", fg: "#166534" };
  if (val >= 0.68) return { bg: "#fef3c7", fg: "#92400e" };
  return { bg: "#fee2e2", fg: "#b91c1c" };
}

function Scope({ dt, alertIdx }: { dt: number[]; alertIdx: number[] }) {
  const w = 780;
  const h = 44;
  const minMs = 9.0;
  const maxMs = 13.0;
  const mapY = (v: number) =>
    Math.max(3, Math.min(h - 3, h - ((v - minMs) / (maxMs - minMs)) * (h - 6) - 3));
  const pts = dt
    .map((v, i) => `${((i / Math.max(1, MAX_HIST - 1)) * w).toFixed(1)},${mapY(v).toFixed(1)}`)
    .join(" ");
  const refY = mapY(10.25);
  return (
    <svg viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" width="100%" height={h} style={{ display: "block", background: "#fff", borderRadius: 6, border: "1px solid #e6eaf2" }}>
      <line x1={0} x2={w} y1={refY} y2={refY} stroke="#cbd5e1" strokeDasharray="5 4" strokeWidth={1.1} />
      {dt.length > 1 && <polyline fill="none" stroke="#6349cd" strokeWidth={1.9} points={pts} />}
      {alertIdx.map((idx, k) => {
        const x = (idx / Math.max(1, MAX_HIST - 1)) * w;
        return <line key={k} x1={x} x2={x} y1={0} y2={h} stroke="#dc2626" strokeWidth={2} opacity={0.8} />;
      })}
    </svg>
  );
}

export default function MultiPLC() {
  const [runtimes, setRuntimes] = useState<RuntimeInfo[]>([]);
  const [results, setResults] = useState<ResultsPayload | null>(null);
  const [metric, setMetric] = useState<"fa1000" | "f1">("fa1000");
  const [detector, setDetector] = useState<"D1" | "D2" | "D3" | "D4" | "D5">("D4");
  const [running, setRunning] = useState(false);
  const [fault, setFault] = useState<string>("normal");
  const [speed, setSpeed] = useState<number>(2);
  const [sessionId, setSessionId] = useState<string>("");
  const [lanes, setLanes] = useState<Record<string, LaneHist>>({});
  const wsRef = useRef<WebSocket | null>(null);

  const loadMeta = () => {
    fetch("/api/p2/runtimes").then((r) => r.json()).then(setRuntimes).catch(() => {});
    fetch("/api/p2/results").then((r) => r.json()).then(setResults).catch(() => {});
  };

  useEffect(() => {
    loadMeta();
    const h = setInterval(loadMeta, 5000);
    return () => {
      clearInterval(h);
      wsRef.current?.close();
    };
  }, []);

  const stopSession = async () => {
    wsRef.current?.close();
    wsRef.current = null;
    if (sessionId) {
      fetch(`/api/p2/sessions/${sessionId}/stop`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      }).catch(() => {});
    }
    setRunning(false);
    setSessionId("");
  };

  const startSession = async () => {
    await stopSession();
    const activeIds = runtimes.filter((r) => r.has_trace).map((r) => r.id);
    if (!activeIds.length) return;
    setLanes({});
    const resp = await fetch("/api/p2/sessions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: "replay", runtimes: activeIds, scenario: "normal", duration_s: 90, speed }),
    });
    if (!resp.ok) return;
    const data = await resp.json();
    setSessionId(data.session_id);
    setRunning(true);
    setFault("normal");

    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/api/p2/stream/${data.session_id}`);
    wsRef.current = ws;
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.lanes) {
        setLanes((prev) => {
          const next = { ...prev };
          for (const lf of msg.lanes as LaneFrame[]) {
            const old = next[lf.runtime] || { dt: [], alertIdx: [], latest: null };
            const dt = [...old.dt, lf.dt_ms];
            const dropped = Math.max(0, dt.length - MAX_HIST);
            const trimmedDt = dt.slice(-MAX_HIST);
            let alertIdx = old.alertIdx.map((i) => i - dropped).filter((i) => i >= 0);
            if (lf.alerts.some((a) => a.kind === "motion" || a.kind === "destination")) {
              alertIdx = [...alertIdx, trimmedDt.length - 1];
            }
            next[lf.runtime] = { dt: trimmedDt, alertIdx, latest: lf };
          }
          return next;
        });
      }
      if (msg.done) {
        setRunning(false);
        ws.close();
      }
    };
    ws.onclose = () => setRunning(false);
  };

  const applyFault = async (fid: string) => {
    setFault(fid);
    if (sessionId) {
      await fetch(`/api/p2/sessions/${sessionId}/fault`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ fault: fid }),
      }).catch(() => {});
    }
  };

  const gate = (detector === "D5" ? results?.gate_d5 : results?.gate) || results?.gate || null;
  const testedRids = useMemo(() => {
    if (!results?.timing_profiles) return [];
    return results.timing_profiles.map((t) => t.runtime);
  }, [results]);

  const matrixLookup = useMemo(() => {
    const m = new Map<string, TransferRow>();
    for (const r of results?.transfer_matrix || []) {
      if (r.detector === detector) m.set(`${r.cal_runtime}__${r.test_runtime}`, r);
    }
    return m;
  }, [results, detector]);

  const noiseLookup = useMemo(() => {
    const m = new Map<string, ScoreRow>();
    for (const r of results?.noise_shift_scores || []) {
      if (r.detector === detector) m.set(r.runtime, r);
    }
    return m;
  }, [results, detector]);

  return (
    <div className="mp-root">
      {/* 1. Go / No-Go Gate Verdict Banner */}
      <section className={`mp-banner ${gate ? gate.verdict.toLowerCase() : "pending"}`}>
        <div>
          <div className="mp-banner-title">
            {gate?.verdict === "PASS" ? (
              <ShieldCheck size={20} color="#0d9488" />
            ) : gate?.verdict === "FAIL" ? (
              <ShieldAlert size={20} color="#dc2626" />
            ) : (
              <Activity size={20} color="#6349cd" />
            )}
            {gate
              ? `${gate.detector} Unified IDS Gate: ${gate.verdict} (${gate.passed_count}/${gate.total_count} PLCs passed)`
              : "Multi-PLC benchmark awaiting evaluation results"}
            {gate && (
              <span className={`mp-badge ${gate.verdict.toLowerCase()}`}>{gate.verdict}</span>
            )}
          </div>
          <div className="mp-banner-sub">
            {gate
              ? gate.next_action
              : "Run phase2/evaluate.py to evaluate one unified IDS framework across all recorded PLC runtimes."}
          </div>
        </div>
        <div className="mp-btn-group">
          <button
            className={`mp-chip ${detector === "D4" ? "fault active" : ""}`}
            onClick={() => setDetector("D4")}
          >
            Phase 2A: D4 Baseline
          </button>
          {results?.gate_d5 && (
            <button
              className={`mp-chip ${detector === "D5" ? "safe active" : ""}`}
              onClick={() => setDetector("D5")}
            >
              Phase 2B: D5 Unified Fix
            </button>
          )}
          <a className="secondary" href="/api/p2/export.csv">
            <Download size={15} /> Export Phase 2 CSV
          </a>
        </div>
      </section>

      {/* 2. PLC Fleet Status Cards */}
      <section className="mp-fleet">
        {runtimes.map((rt) => {
          const live = lanes[rt.id]?.latest;
          const alerting = !!live && live.alerts.some((a) => a.kind === "motion" || a.kind === "destination");
          return (
            <div
              key={rt.id}
              className={`mp-plc-card ${running && rt.has_trace ? "active" : ""} ${alerting ? "alerting" : ""}`}
            >
              <div className="mp-plc-head">
                <div>
                  <div className="mp-plc-name">{rt.label}</div>
                  <div className="mp-plc-arch">{rt.architecture}</div>
                </div>
                <i
                  className={`mp-dot ${rt.online && rt.port ? "on" : rt.has_trace ? "sim" : ""}`}
                  title={rt.online && rt.port ? "Live daemon reachable" : rt.has_trace ? "Trace recorded" : "Offline"}
                />
              </div>
              <div className="mp-plc-tags">
                <span className="mp-badge proto">{rt.protocol.replace("_", " ")}</span>
                {rt.holdout && <span className="mp-badge holdout">Holdout</span>}
                {rt.online && rt.port ? (
                  <span className="mp-badge online">Live :{rt.port}</span>
                ) : rt.has_trace ? (
                  <span className="mp-badge">Recorded</span>
                ) : (
                  <span className="mp-badge warn">No trace</span>
                )}
              </div>
              <div className="mp-plc-metrics">
                <div>
                  <span>Median / P99</span>
                  <strong>
                    {rt.profile ? `${rt.profile.median_ms.toFixed(2)} / ${rt.profile.p99_ms.toFixed(2)} ms` : "—"}
                  </strong>
                </div>
                <div>
                  <span>RTT / Lag-1</span>
                  <strong>
                    {rt.profile
                      ? `${rt.profile.rtt_median_ms !== null ? rt.profile.rtt_median_ms.toFixed(2) + " ms" : "HAL"} · ${rt.profile.lag1 ?? "—"}`
                      : "—"}
                  </strong>
                </div>
              </div>
            </div>
          );
        })}
      </section>

      {/* 3. Synchronized Live Race & Presenter Fault Injection */}
      <section className="mp-panel">
        <div className="mp-panel-head">
          <div>
            <h2>
              <Zap size={17} color="#6349cd" /> Synchronized Multi-PLC Race
            </h2>
            <p>
              The exact same parcel stream &amp; fault hits every PLC simultaneously. Red vertical lines mark D4 integrity alerts.
            </p>
          </div>
          <div className="mp-btn-group">
            {[1, 2, 5].map((sp) => (
              <button
                key={sp}
                className={`mp-chip ${speed === sp ? "active" : ""}`}
                onClick={() => setSpeed(sp)}
                disabled={running}
              >
                {sp}×
              </button>
            ))}
          </div>
        </div>

        <div className="mp-controls">
          <div className="mp-btn-group">
            {!running ? (
              <button className="primary" onClick={startSession}>
                <Play size={15} /> Run All PLCs
              </button>
            ) : (
              <button className="secondary" onClick={stopSession}>
                <Pause size={15} /> Pause
              </button>
            )}
            <button
              className="mp-chip"
              onClick={() => {
                stopSession();
                setLanes({});
                setFault("normal");
              }}
            >
              <RotateCcw size={14} /> Reset
            </button>
          </div>
          <div className="mp-btn-group">
            <span style={{ fontSize: 11.5, fontWeight: 650, color: "#697385", marginRight: 4 }}>
              INJECT FAULT:
            </span>
            {FAULTS.map((f) => (
              <button
                key={f.id}
                className={`mp-chip ${f.safe ? "safe" : "fault"} ${fault === f.id ? "active" : ""}`}
                onClick={() => applyFault(f.id)}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>

        <div className="mp-lanes">
          {runtimes.filter((r) => r.has_trace).map((rt) => {
            const lh = lanes[rt.id];
            const lf = lh?.latest;
            const pct = lf && lf.present ? Math.min(96, Math.max(0, (lf.pos_mm / 800) * 96)) : -10;
            const hitNow = !!lf && lf.alerts.some((a) => a.kind === "motion" || a.kind === "destination");
            return (
              <div key={rt.id} className="mp-lane">
                <div className="mp-lane-label">
                  <strong>{SHORT_NAMES[rt.id] || rt.label}</strong>
                  <small>
                    {lf
                      ? `dt=${lf.dt_ms.toFixed(2)}ms · HB=${lf.heartbeat}`
                      : `ready · ${rt.protocol}`}
                  </small>
                </div>
                <div className="mp-scope-wrap">
                  <Scope dt={lh?.dt || []} alertIdx={lh?.alertIdx || []} />
                  <div className="mp-belt">
                    {pct >= 0 && (
                      <div
                        className={`mp-belt-parcel ${hitNow ? "alert" : ""}`}
                        style={{ left: `${pct}%` }}
                      />
                    )}
                  </div>
                </div>
                <div className="mp-lane-status">
                  <div className="mp-io-row">
                    <span className={`mp-io ${lf?.present ? "on" : ""}`}>M</span>
                    <span className={`mp-io ${lf?.gate_a ? "on" : ""}`}>GA</span>
                    <span className={`mp-io ${lf?.gate_b ? "on" : ""}`}>GB</span>
                  </div>
                  <div style={{ color: lf && lf.total_alerts > 0 ? "#dc2626" : "#64748b", fontWeight: 650 }}>
                    {lf ? `${lf.total_alerts} alerts · P${lf.parcel}` : "waiting"}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* 4. Cross-PLC Transfer Heatmap & Per-PLC Gate Breakdown */}
      <div className="mp-split">
        <section className="mp-panel">
          <div className="mp-panel-head">
            <div>
              <h2>Cross-PLC Transfer Matrix ({testedRids.length}×{testedRids.length})</h2>
              <p>
                {detector === "D5"
                  ? "D5 is calibration-free (online adaptive MAD scale), so every runtime is evaluated identically with zero per-PLC tuning."
                  : "Rows = calibrated on PLC · Columns = tested on PLC. Purple outline = same-PLC baseline."}
              </p>
            </div>
            <div className="mp-btn-group">
              <button className={`mp-chip ${metric === "fa1000" ? "active" : ""}`} onClick={() => setMetric("fa1000")}>
                FA / 1,000
              </button>
              <button className={`mp-chip ${metric === "f1" ? "active" : ""}`} onClick={() => setMetric("f1")}>
                F1 Score
              </button>
            </div>
          </div>
          <div className="mp-btn-group" style={{ marginBottom: 10 }}>
            {(["D1", "D2", "D3", "D4", "D5"] as const).map((d) => (
              <button key={d} className={`mp-chip ${detector === d ? "active" : ""}`} onClick={() => setDetector(d)}>
                {d === "D5" ? "D5 Adaptive (Fix)" : d}
              </button>
            ))}
          </div>
          {testedRids.length > 0 ? (
            <table className="mp-matrix">
              <thead>
                <tr>
                  <th className="rowh">Cal ↓ \ Test →</th>
                  {testedRids.map((rid) => (
                    <th key={rid}>{SHORT_NAMES[rid] || rid}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {testedRids.map((src) => (
                  <tr key={src}>
                    <th className="rowh">{SHORT_NAMES[src] || src}</th>
                    {testedRids.map((dst) => {
                      const row = matrixLookup.get(`${src}__${dst}`);
                      if (!row) return <td key={dst} className="mp-cell">—</td>;
                      const val = metric === "fa1000" ? row.fa1000 : row.f1;
                      const { bg, fg } = cellColor(val, metric);
                      return (
                        <td
                          key={dst}
                          className={`mp-cell ${src === dst ? "diag" : ""}`}
                          style={{ background: bg, color: fg }}
                          title={`Cal: ${src} → Test: ${dst} | Recall: ${(row.recall * 100).toFixed(1)}% | FA/1k: ${row.fa1000}`}
                        >
                          {metric === "fa1000" ? val.toFixed(1) : val.toFixed(3)}
                          <small>{(row.recall * 100).toFixed(0)}% rec</small>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="mp-empty">No transfer matrix results yet.</div>
          )}
        </section>

        <section className="mp-panel">
          <div className="mp-panel-head">
            <div>
              <h2>Unified {detector} Scoreboard &amp; Gate Checks</h2>
              <p>Same-PLC test metrics, +50% sensor noise stress test, and pass/fail verdict per runtime.</p>
            </div>
          </div>
          {results?.ready ? (
            <table className="mp-table">
              <thead>
                <tr>
                  <th>PLC Runtime</th>
                  <th>FA/1k</th>
                  <th>Recall</th>
                  <th>F1</th>
                  <th>Noise FA/1k</th>
                  <th>Gate</th>
                </tr>
              </thead>
              <tbody>
                {testedRids.map((rid) => {
                  const s = matrixLookup.get(`${rid}__${rid}`);
                  const ns = noiseLookup.get(rid);
                  const g = gate?.per_plc.find((x) => x.runtime === rid);
                  return (
                    <tr key={rid}>
                      <td className="name">
                        {SHORT_NAMES[rid] || rid}
                        {g?.holdout && (
                          <span className="mp-badge holdout" style={{ marginLeft: 6 }}>
                            Holdout
                          </span>
                        )}
                      </td>
                      <td>{s ? s.fa1000.toFixed(1) : "—"}</td>
                      <td>{s ? `${(s.recall * 100).toFixed(1)}%` : "—"}</td>
                      <td>{s ? s.f1.toFixed(3) : "—"}</td>
                      <td style={{ color: ns && ns.fa1000 > 100 ? "#dc2626" : undefined, fontWeight: ns && ns.fa1000 > 100 ? 700 : undefined }}>
                        {ns ? ns.fa1000.toFixed(1) : "—"}
                      </td>
                      <td>
                        {g ? (
                          <span
                            className={`mp-badge ${g.status.toLowerCase()}`}
                            title={g.reasons.join(" · ") || "All criteria met"}
                          >
                            {g.status === "FAIL" && <AlertTriangle size={11} />}
                            {g.status}
                          </span>
                        ) : (
                          "—"
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          ) : (
            <div className="mp-empty">No benchmark scores recorded yet.</div>
          )}
        </section>
      </div>

      {/* 5. Measured Multi-PLC Timing Profile Comparison */}
      {results?.ready && results.timing_profiles.length > 0 && (
        <section className="mp-panel">
          <div className="mp-panel-head">
            <div>
              <h2>Measured Real-PLC Timing Profiles</h2>
              <p>All intervals recorded directly from real open-source PLC runtimes on this Linux host (no synthetic timing generators).</p>
            </div>
          </div>
          <table className="mp-table">
            <thead>
              <tr>
                <th>Runtime</th>
                <th>Architecture</th>
                <th>Protocol</th>
                <th>Samples</th>
                <th>Median (ms)</th>
                <th>P99 (ms)</th>
                <th>Max (ms)</th>
                <th>Lag-1 r</th>
                <th>RTT Med / P99</th>
              </tr>
            </thead>
            <tbody>
              {results.timing_profiles.map((t) => (
                <tr key={t.runtime}>
                  <td className="name">
                    {t.label}
                    {t.holdout && (
                      <span className="mp-badge holdout" style={{ marginLeft: 6 }}>
                        Holdout
                      </span>
                    )}
                  </td>
                  <td className="name" style={{ fontWeight: 500, color: "#475569" }}>{t.architecture}</td>
                  <td><span className="mp-badge proto">{t.protocol.replace("_", " ")}</span></td>
                  <td>{t.samples.toLocaleString()}</td>
                  <td>{t.median_ms.toFixed(3)}</td>
                  <td style={{ fontWeight: t.p99_ms > 10.5 ? 700 : undefined, color: t.p99_ms > 10.5 ? "#b45309" : undefined }}>
                    {t.p99_ms.toFixed(3)}
                  </td>
                  <td style={{ fontWeight: t.max_ms > 15 ? 700 : undefined, color: t.max_ms > 15 ? "#dc2626" : undefined }}>
                    {t.max_ms.toFixed(3)}
                  </td>
                  <td>{t.lag1 !== null ? t.lag1.toFixed(3) : "—"}</td>
                  <td>{t.rtt_median_ms !== null ? `${t.rtt_median_ms.toFixed(2)} / ${t.rtt_p99_ms?.toFixed(2)} ms` : "local HAL"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}
