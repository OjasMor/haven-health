import { expect, it, describe } from "vitest";
import type { LabSeries, LabPoint } from "../../api/types";
import { personalComparison, questions } from "../patterns";
import { sinceReadings, personalHistory } from "../changes";

function series(key: string, unit: string, points: LabPoint[]): LabSeries {
  return { key, title: key, unit, points, latest: points.at(-1)!, count: points.length };
}
const day = (n: number) => new Date(Date.UTC(2026, 2, 29 + n)).toISOString().slice(0, 10);
const point = (n: number, value: number, extra: Partial<LabPoint> = {}): LabPoint =>
  ({ value, date: day(n), record_id: String(n), source: "apple_health", ...extra });

describe("Matched weekdays", () => {
  const steps = series("steps", "steps", [point(-8, 4000), point(-1, 6000)]);
  const sleep = series("sleep_hours", "h", [point(-7, 7), point(0, 8)]);
  const compare = (x = steps, y = sleep) => personalComparison([x,y], questions[0], 4, day(1));
  it("uses the morning after activity and never substitutes an adjacent date", () => {
    expect(compare()?.current).toMatchObject({ up: 1, down: 0, incomplete: 13 });
    expect(personalComparison([steps,sleep], questions[1], 4, day(1))?.current.pairs).toHaveLength(0);
    expect(personalComparison([steps,sleep], questions[0], 4, day(0))?.current.pairs).toHaveLength(0);
  });
  it("keeps disjoint windows over daylight saving time and shows contrary pairs", () => {
    const values = (offset: number) => Array.from({ length: 56 }, (_, i) => point(i-55+offset, i));
    const x = series("steps", "steps", values(-1));
    const y = series("sleep_hours", "h", values(0).map((v,i) => ({ ...v, value: i < 28 ? 6 + i/10 : 10 - i/10 })));
    const periods = compare(x,y)!;
    expect(periods.previous.up).toBe(14);
    expect(periods.current.down).toBe(14);
    const pairs = [...periods.previous.pairs, ...periods.current.pairs];
    expect(new Set(pairs.flatMap(p => [p.low.x.id, p.high.x.id])).size).toBe(56);
  });
  it("excludes unreliable dates, units and sources", () => {
    for (const p of [point(-1, 12, { source: "manual" }), point(-1, 12, { revision: "corrected" }),
      point(-1, 53, { date: "2026-02-31" }), point(-1, 12, { record_id: null })]) {
      expect(compare({ ...steps, points: [steps.points[0], p] })?.current.pairs).toHaveLength(0);
    }
    expect(compare({ ...steps, points: [...steps.points, point(-1, 5)] })?.current.pairs).toHaveLength(0);
    expect(compare(steps, { ...sleep, unit: "min" })?.current.pairs).toHaveLength(0);
  });
  it("reports input ties separately and uses the displayed sleep precision", () => {
    expect(compare({ ...steps, points: [point(-8,0), point(-1,0)] })?.current.equal).toBe(1);
    expect(compare(steps, { ...sleep, points: [point(-7,7), point(0,7.001)] })?.current.same).toBe(1);
  });
});

describe("Changes since a visit", () => {
  const points = [12,13,9,17].map((v,i) => point(i,v,{ provider:"Clinic", test_code:"a", source:"fhir" }));
  const results = (p = points) => sinceReadings([series("a", "mg", p)], day(1), day(3));
  it("uses the last result on or before the visit, not an intervening test", () => {
    const [r] = results([...points,point(4,6)]);
    expect(r.prior?.value).toBe(13);
    expect(r.point.value).toBe(17);
    expect(personalHistory(r)).toMatchObject({ low:{value:9}, high:{value:13}, position:"Higher" });
    expect(results(points.slice(0,2))).toEqual([]);
  });
  it("withholds spans for short, revised, duplicate and inconsistent histories", () => {
    expect(personalHistory(results(points.slice(1))[0])).toBeNull();
    for (const change of [{provider:"Other"}, {test_code:"b"}, {ref_low:4}, {value:null},
      {original_unit:"g"}, {record_id:"2"}, {revision:"unknown" as const}]) {
      const [r] = results([{ ...points[0], ...change }, ...points.slice(1)]);
      expect(personalHistory(r)).toBeNull();
    }
    expect(results([...points,points[3]])[0].caution).toBe("Multiple readings");
    expect(results([...points,points[1]])[0].caution).toBe("Multiple readings");
  });
});
