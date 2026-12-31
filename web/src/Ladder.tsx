import { useState, useEffect } from "react";
import { Plus, Trash2, X, ArrowUp, ArrowDown } from "lucide-react";
import {
  addresses,
  parse,
  format,
  tags,
  type Rung,
  type State,
} from "./circuit";
const targets = [...tags("Q"), ...tags("M"), ...tags("T", 4)];
export default function Ladder({
  code,
  apply,
  cpu,
  pause,
  dirtyChanged,
}: {
  code: string;
  apply: (x: string) => void;
  cpu: State["cpus"][string] | undefined;
  pause: () => void;
  dirtyChanged: (v: boolean) => void;
}) {
  const [draft, write] = useState(code),
    [text, edit] = useState(false);
  const dirty = draft !== code;
  useEffect(() => dirtyChanged(dirty), [dirty, dirtyChanged]);
  let rows: Rung[] = [],
    error = "";
  try {
    rows = parse(draft);
  } catch (e) {
    error = (e as Error).message;
  }
  function modify(fn: () => void) {
    pause();
    fn();
    write(format(rows));
  }
  const free = targets.filter((t) => !rows.some((r) => r.coil === t));
  const options = (values: string[]) =>
    values.map((x) => <option key={x}>{x}</option>);
  return (
    <div className="ld">
      <div className="flexbar slim">
        <div className="segments">
          <button
            className={!text ? "sel" : ""}
            disabled={!!error}
            onClick={() => edit(false)}
          >
            Ladder
          </button>
          <button className={text ? "sel" : ""} onClick={() => edit(true)}>
            Text
          </button>
        </div>
        {dirty ? (
          <>
            <small>Unapplied draft</small>
            <button onClick={() => write(code)}>Discard</button>
            <button
              className="primary"
              disabled={!!error}
              onClick={() => {
                const s = format(rows);
                apply(s);
                write(s);
              }}
            >
              Apply program
            </button>
          </>
        ) : (
          <small>Applied program · {rows.length} rungs</small>
        )}
      </div>
      {text ? (
        <>
          <textarea
            aria-label="Ladder source"
            value={draft}
            maxLength={3000}
            spellCheck={false}
            onChange={(e) => {
              pause();
              write(e.target.value);
            }}
          />
          <p>
            One coil per line. Use &amp; for series, | for parallel and ! for a
            normally closed contact. Series takes precedence.
          </p>
          <pre>{"M0 = I0 | M0 & !I1\nT0(500) = M0\nQ0 = T0"}</pre>
        </>
      ) : (
        <div className="rungs">
          {rows.map((r, i) => (
            <div className="rung" key={i}>
              <div className="flexbar">
                <code>RUNG {String(i + 1).padStart(2, "0")}</code>
                <button
                  disabled={r.branches.length >= 6}
                  onClick={() => modify(() => r.branches.push(["I0"]))}
                >
                  <Plus /> Parallel
                </button>
                <button
                  title="Move up"
                  disabled={!i}
                  onClick={() =>
                    modify(() => rows.splice(i - 1, 0, ...rows.splice(i, 1)))
                  }
                >
                  <ArrowUp />
                </button>
                <button
                  title="Move down"
                  disabled={i === rows.length - 1}
                  onClick={() =>
                    modify(() => rows.splice(i + 1, 0, ...rows.splice(i, 1)))
                  }
                >
                  <ArrowDown />
                </button>
                <button
                  title="Remove rung"
                  onClick={() => modify(() => rows.splice(i, 1))}
                >
                  <Trash2 />
                </button>
              </div>
              <div className="rungscroll">
                <div className="ladderline">
                  <div className="branches">
                    {r.branches.map((b, j) => (
                      <div className="branch" key={j}>
                        {b.map((c, k) => (
                          <div
                            className={
                              "contact " +
                              (!dirty && cpu?.power[i]?.[j]?.[k] ? "hot" : "")
                            }
                            key={k}
                          >
                            <button
                              title="Toggle normally closed"
                              onClick={() =>
                                modify(
                                  () =>
                                    (b[k] = c.startsWith("!")
                                      ? c.slice(1)
                                      : "!" + c),
                                )
                              }
                            >
                              {c.startsWith("!") ? "─|/|─" : "─| |─"}
                            </button>
                            <select
                              aria-label={
                                "Contact " +
                                (i + 1) +
                                "-" +
                                (j + 1) +
                                "-" +
                                (k + 1)
                              }
                              value={c.replace("!", "")}
                              onChange={(e) =>
                                modify(
                                  () =>
                                    (b[k] =
                                      (c.startsWith("!") ? "!" : "") +
                                      e.target.value),
                                )
                              }
                            >
                              {options(addresses)}
                            </select>
                            <button
                              title="Remove contact"
                              disabled={
                                b.length === 1 && r.branches.length === 1
                              }
                              onClick={() =>
                                modify(() =>
                                  b.length === 1
                                    ? r.branches.splice(j, 1)
                                    : b.splice(k, 1),
                                )
                              }
                            >
                              <X />
                            </button>
                          </div>
                        ))}
                        <button
                          className="series"
                          title="Add series contact"
                          disabled={b.length >= 8}
                          onClick={() => modify(() => b.push("I0"))}
                        >
                          <Plus />
                        </button>
                      </div>
                    ))}
                  </div>
                  <div className="crossbar" />
                  <div
                    className={
                      "contact coil " +
                      (!dirty && cpu?.bits[r.coil] ? "hot" : "")
                    }
                  >
                    <b>{r.delay ? "TON" : "─( )─"}</b>
                    <select
                      aria-label={"Coil " + (i + 1)}
                      value={r.coil}
                      onChange={(e) =>
                        modify(() => {
                          r.coil = e.target.value;
                          r.delay = r.coil.startsWith("T") ? 500 : 0;
                        })
                      }
                    >
                      {options([r.coil, ...free])}
                    </select>
                    {!!r.delay && (
                      <label>
                        <input
                          aria-label="Timer milliseconds"
                          type="number"
                          min="1"
                          max="60000"
                          value={r.delay}
                          onChange={(e) =>
                            modify(
                              () =>
                                (r.delay = Math.min(
                                  60000,
                                  Math.max(
                                    1,
                                    Math.round(Number(e.target.value) || 1),
                                  ),
                                )),
                            )
                          }
                        />{" "}
                        ms
                      </label>
                    )}
                  </div>
                </div>
              </div>
            </div>
          ))}
          <button
            className="secondary"
            disabled={!free.length}
            onClick={() =>
              modify(() =>
                rows.push({
                  coil: free[0],
                  delay: free[0].startsWith("T") ? 500 : 0,
                  branches: [["I0"]],
                }),
              )
            }
          >
            <Plus /> Add rung
          </button>
          <p>
            Click a contact symbol to flip NO / NC. The + on a branch adds a
            series contact. Green shows energized paths.
          </p>
        </div>
      )}
      {error && <p className="error">{error}</p>}
      <p>
        Inputs I0–I7 · Outputs Q0–Q7 · Memory M0–M7 · On-delay timers T0–T3 in
        ms · Constants 0 and 1
      </p>
    </div>
  );
}
