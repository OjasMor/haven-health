import type { LabPoint, LabSeries } from "../api/types";
import { historyCaution, readingsOnDay, varyingRanges, type Reading } from "./labs";

function validDay(day: string) {
  const t = Date.parse(day);
  return /^\d{4}-\d{2}-\d{2}$/.test(day) && Number.isFinite(t) && new Date(t).toISOString().slice(0, 10) === day;
}

/** Observed values, never a replacement for the range printed on a report.
 * Require three earlier dates with the same unit, source and range. */
export function personalHistory(r: Reading) {
  const { point, series } = r;
  const points = series.points.filter(p => !p.date || p.date <= point.date);
  if (r.caution || !series.unit || !point.record_id || points.length < 4 ||
      historyCaution(points) || varyingRanges(points) ||
      points.some(p => !validDay(p.date) || !p.record_id || !Number.isFinite(p.value) || p.value2 != null ||
        p.text || (p.original_unit && p.original_unit !== series.unit) ||
        p.source !== point.source || (p.provider || "") !== (point.provider || "") || (p.test_code || "") !== (point.test_code || "")) ||
      new Set(points.map(p => p.record_id)).size !== points.length) return null;
  const past = points.filter(p => p.date < point.date);
  if (past.length !== points.length - 1 || point.value == null) return null;
  const low = past.reduce((a, b) => a.value! < b.value! ? a : b);
  const high = past.reduce((a, b) => a.value! > b.value! ? a : b);
  const position = point.value > high.value! ? "Higher" : point.value < low.value! ? "Lower" : "Within";
  return { low, high, past, position };
}

/** The last dated result in the interval versus the last one on or before
 * the selected day. A same-day repeat or revision must not become a delta. */
export function sinceReadings(list: LabSeries[], since: string, through: string) {
  const latest = (points: LabPoint[]) => {
    const date = points.reduce((d, p) => p.date > d ? p.date : d, "");
    return points.filter(p => p.date === date);
  };
  return list.flatMap(series => {
    const dated = series.points.filter(p => validDay(p.date) && p.date <= through);
    const recent = latest(dated.filter(p => p.date > since));
    const prior = latest(dated.filter(p => p.date <= since));
    return readingsOnDay(series, recent, prior).map(r => {
      const pair = r.prior && [r.point, r.prior];
      const caution = r.caution || (pair && ((r.point.provider || "") !== (r.prior?.provider || "") ||
        (r.point.test_code || "") !== (r.prior?.test_code || "") ? "Check test source" : varyingRanges(pair) ? "Reference ranges differ" :
        (!series.unit || pair.some(p => p.original_unit && p.original_unit !== series.unit)) ? "Check units" : undefined));
      return { ...r, caution };
    });
  }).sort((a,b) => Number(!!b.point.flag?.startsWith("critical")) - Number(!!a.point.flag?.startsWith("critical")) ||
    b.point.date.localeCompare(a.point.date) || a.series.title.localeCompare(b.series.title));
}
