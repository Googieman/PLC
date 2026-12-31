import { Engine, type Project, type Fault } from "./circuit";
import csv from "../../recordings/sorter.csv?raw";
const intervals = csv
  .trim()
  .split("\n")
  .slice(1)
  .map((row) => Number(row.split(",")[1]) / 1e6);
let engine: Engine,
  playing = false,
  speed = 1,
  previous = 0,
  credit = 0,
  lastSent = 0;
const send = () => self.postMessage({ state: engine.state, playing, speed });
function advance(now: number) {
  if (!playing) return;
  // Limit catch-up after the machine sleeps. Never skip a PLC scan.
  credit += Math.min(200, Math.max(0, now - previous)) * speed;
  previous = now;
  while (credit >= engine.nextDt()) {
    credit -= engine.nextDt();
    engine.step();
  }
}
self.onmessage = ({
  data,
}: {
  data: {
    action: string;
    project: Project;
    speed: number;
    id: string;
    fault: Fault;
  };
}) => {
  const now = performance.now();
  advance(now);
  switch (data.action) {
    case "init":
      engine = new Engine(data.project, intervals);
      playing = false;
      credit = 0;
      break;
    case "play":
      playing = true;
      previous = now;
      break;
    case "pause":
      playing = false;
      break;
    case "step":
      playing = false;
      credit = 0;
      engine.step();
      break;
    case "speed":
      speed = data.speed;
      break;
    case "break":
      engine.breakWire(data.id);
      break;
    case "switch":
      engine.toggle(data.id);
      break;
    case "fault":
      engine.fault(data.fault, data.id);
      break;
    case "clear":
      for (const pin of Object.keys(engine.state.broken)) engine.breakWire(pin);
      for (const k of Object.keys(engine.state.faults))
        engine.fault(k as Fault, "");
      break;
  }
  send();
};
setInterval(() => {
  if (!playing) return;
  const now = performance.now();
  advance(now);
  if (now - lastSent >= 32) {
    send();
    lastSent = now;
  }
}, 8);
