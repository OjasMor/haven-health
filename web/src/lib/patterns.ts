import type { LabPoint, LabSeries } from "../api/types";
import { isoDate, today } from "./format";

// Daily summaries from Haven's Apple Health importer. Sleep is dated by the
// morning it ends. Do not treat individual samples or manual notes as totals.
export const questions = [
  { id: "walk", title: "Do I sleep longer after days with more steps?",
    x: "steps", y: "sleep_hours", offset: 1, higher: "More steps", lower: "Fewer steps",
    up: "Longer sleep", down: "Shorter sleep", context: "after more steps" },
  { id: "move", title: "Do I walk more after a longer night’s sleep?",
    x: "sleep_hours", y: "steps", offset: 0, higher: "Longer sleep", lower: "Shorter sleep",
    up: "More steps", down: "Fewer steps", context: "after longer sleep" },
  { id: "pulse", title: "How does my resting heart rate vary after longer sleep?",
    x: "sleep_hours", y: "resting_heart_rate", offset: 0, higher: "Longer sleep", lower: "Shorter sleep",
    up: "Higher resting pulse", down: "Lower resting pulse", context: "after longer sleep" },
] as const;
export type Question = typeof questions[number];
export type Metric = Question["x"] | Question["y"];
export type Weeks = 4 | 8 | 12;
export const minimumPairs = 7; // display threshold only, never a significance test
export const metrics = {
  steps: { name: "Steps", units: ["steps", "count"] },
  sleep_hours: { name: "Sleep", units: ["h", "hours"] },
  resting_heart_rate: { name: "Resting heart rate", units: ["bpm", "/min"] },
};

type Observation = { id: string; date: string; value: number };
type Day = { x: Observation; y: Observation };
type Pair = { low: Day; high: Day; delta: number };
const dayMs = 86400000;
const stamp = (n: number) => new Date(n * dayMs).toISOString().slice(0, 10);

function daily(series: LabSeries[], key: Metric, cutoff: number) {
  const values = new Map<number, Observation | null>();
  for (const s of series) {
    if (s.key !== key) continue;
    for (const p of s.points) {
      if (p.source !== "apple_health" || !/^\d{4}-\d{2}-\d{2}$/.test(p.date)) continue;
      // UTC day indices are only used for arithmetic on calendar labels, even across DST.
      const date = Date.parse(p.date) / dayMs;
      if (!Number.isInteger(date) || date >= cutoff || stamp(date) !== p.date) continue;
      if (values.has(date) || !p.record_id || !usable(s, p, key)) values.set(date, null);
      else values.set(date, { id: p.record_id, date: p.date, value: key === "sleep_hours" ? Math.round(p.value * 60) / 60 : p.value });
    }
  }
  return values;
}

function usable(s: LabSeries, p: LabPoint, key: Metric): p is LabPoint & { value: number } {
  return metrics[key].units.includes(s.unit ?? "") && !p.revision && !p.text &&
    p.value2 == null && p.value != null && Number.isFinite(p.value) && p.value >= 0 &&
    (key === "steps" || p.value > 0) && (key !== "sleep_hours" || p.value <= 24);
}

export function personalComparison(list: LabSeries[], q: Question, weeks: Weeks, now = isoDate(today())) {
  const cutoff = Date.parse(now) / dayMs;
  const inputs = daily(list, q.x, cutoff);
  const outcomes = daily(list, q.y, cutoff);
  if (!inputs.size || !outcomes.size) return null;
  const day = (n: number) => {
    const x = inputs.get(n - q.offset), y = outcomes.get(n);
    return x && y ? { x, y } : null;
  };
  // Use fixed, non-overlapping weeks. Do not search for a more impressive
  // result, substitute another date for a gap, or count the same day twice.
  const window = (end: number) => {
    const first = end - weeks * 7 + 1;
    const pairs: Pair[] = [];
    let incomplete = 0, equal = 0;
    for (let block = end; block >= first; block -= 14) {
      for (let i = 0; i < 7; i++) {
        const a = day(block - i), b = day(block - i - 7);
        if (!a || !b) { incomplete++; continue; }
        if (a.x.value === b.x.value) { equal++; continue; }
        const [low, high] = a.x.value < b.x.value ? [a, b] : [b, a];
        pairs.push({ low, high, delta: high.y.value - low.y.value });
      }
    }
    const up = pairs.filter(p => p.delta > 0).length;
    const down = pairs.filter(p => p.delta < 0).length;
    return { pairs, start: stamp(first), end: stamp(end), incomplete, equal, up, down, same: pairs.length - up - down };
  };
  const latest = Math.max(...outcomes.keys(), ...inputs.keys());
  const sunday = latest - new Date(latest * dayMs).getUTCDay();
  return { current: window(sunday), previous: window(sunday - weeks * 7) };
}
export type ComparisonWindow = NonNullable<ReturnType<typeof personalComparison>>["current"];
