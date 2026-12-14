import { useMemo, useState } from "react";
import type { LabSeries } from "../api/types";
import { useApp } from "../app/state";
import { formatValue, longDate, shortDate } from "../lib/format";
import { metrics, minimumPairs, personalComparison, questions, type ComparisonWindow, type Metric, type Question, type Weeks } from "../lib/patterns";
import { href } from "../lib/router";
import { Icon } from "./Icon";
import { Button, IconButton, Segmented } from "./ui";
import { VisitQuestions } from "./VisitQuestions";
import "../styles/patterns.css";

function dates(period: ComparisonWindow) {
  return shortDate(period.start) + " – " + shortDate(period.end);
}

function counts(q: Question, period: ComparisonWindow) {
  return ([
    { label: q.up, key: "up", sign: 1 },
    { label: q.down, key: "down", sign: -1 },
    { label: "No change", key: "same", sign: 0 },
  ] as const).map(({ label, key, sign }) => ({ label, sign, count: period[key] }));
}

function summary(q: Question, period: ComparisonWindow) {
  return counts(q, period).map(row => row.label + " in " + row.count).join(", ").toLowerCase();
}

function Breakdown({ period, q }: { period: ComparisonWindow; q: Question }) {
  return <div className="breakdown">
    {counts(q, period).map(({ label, count, sign }) => <div key={sign} data-sign={sign}>
      <span>{label}</span>
      <span className="pattern-track" aria-hidden="true"><i style={{ width: count * 100 / period.pairs.length + "%" }} /></span>
      <strong className="num">{count}</strong>
    </div>)}
  </div>;
}

function amount(key: Metric, n: number) {
  if (key === "sleep_hours") {
    const minutes = Math.round(n * 60);
    return Math.floor(minutes / 60) + "h " + minutes % 60 + "m";
  }
  return formatValue(n) + (key === "steps" ? " steps" : " bpm");
}

function PairReader({ period, q }: { period: ComparisonWindow; q: Question }) {
  const { openPanel } = useApp();
  const [direction, filter] = useState<number | null>(null);
  const [index, select] = useState(0);
  const pairs = direction == null ? period.pairs : period.pairs.filter(p => Math.sign(p.delta) === direction);
  const pair = pairs[index];
  if (!pair) return null;
  const source = (key: Metric, item: typeof pair.high.x) => (
    <button type="button" onClick={() => openPanel({ kind: "record", id: item.id, label: metrics[key].name })}>
      <span className="sr-only">Open {metrics[key].name} record</span>
      <span className="num">{amount(key, item.value)}</span>
      <span>{shortDate(item.date)}</span>
      <Icon name="chevronRight" size={16} />
    </button>
  );
  return <section className="pair-reader">
    <header>
      <h3>Check the dates</h3>
      <div className="pair-nav">
        <IconButton icon="chevronLeft" label="Previous pair" disabled={!index} onClick={() => select(index - 1)} />
        <span className="small num">{index + 1} of {pairs.length}</span>
        <IconButton icon="chevronRight" label="Next pair" disabled={index + 1 === pairs.length} onClick={() => select(index + 1)} />
      </div>
    </header>
    <div role="group" className="pair-filter" aria-label="Which pairs to inspect">
      {[{ label: "All pairs", sign: null, count: period.pairs.length }, ...counts(q, period)].map(r =>
        r.count > 0 && <button key={r.label} type="button" aria-pressed={direction === r.sign}
          onClick={() => { filter(r.sign); select(0); }}>{r.label}</button>)}
    </div>
    <div aria-live="polite" aria-atomic="true">
      {[pair.high, pair.low].map((day, i) => (
        <div className="pair-reading" key={day.x.date}>
          <strong>{i ? q.lower : q.higher}</strong>
          {source(q.x, day.x)}
          <Icon name="arrowRight" size={17} />
          {source(q.y, day.y)}
        </div>
      ))}
    </div>
    <p className="soft small">{q.offset ? "Sleep is dated by the morning you wake up." : "Sleep and the day’s reading share a wake date."} Select a value to open its source.</p>
  </section>;
}

function Coverage({ period, weeks }: { period: ComparisonWindow; weeks: Weeks }) {
  return <p className="small soft">Of {weeks * 7 / 2} possible pairs, {period.pairs.length} counted, {period.incomplete} had missing or ambiguous readings and {period.equal} had identical starting values.</p>;
}

function Findings({ q, current, previous, weeks, memberId }: {
  q: Question; current: ComparisonWindow; previous: ComparisonWindow; weeks: Weeks; memberId: string;
}) {
  const [save, setSave] = useState(false);
  const total = current.pairs.length;
  const previousReady = previous.pairs.length >= minimumPairs;
  return <>
    <div className="pattern-windows">
      <div>
        <h3>{total} matched pairs</h3>
        <p className="soft small">{dates(current)}</p>
        <Breakdown q={q} period={current} />
      </div>
      <div>
        <h3>Previous {weeks} weeks</h3>
        <p className="soft small">{dates(previous)}</p>
        {previousReady ? <Breakdown q={q} period={previous} /> :
          <p className="pattern-sparse">Only {previous.pairs.length} of {minimumPairs} pairs available for comparison.</p>}
      </div>
    </div>
    <p className="pattern-summary" role="status">
      {q.id === "walk" ? "After more steps" : "After longer sleep"}, {q.id === "walk" ? "sleep was longer" : q.id === "pulse" ? "resting heart rate was higher" : "step count was higher"} in <strong>{current.up} of {total}</strong> pairs{previousReady && <>, compared with <strong>{previous.up} of {previous.pairs.length}</strong> before</>}. Other differences between days could explain this.
    </p>
    <PairReader period={current} q={q} />
    <div className="pattern-footer">
      <details>
        <summary>How the days were matched</summary>
        <p>Starting with the last completed Sunday in the records, Haven compares the same weekday a week apart, in separate two-week blocks. Each date is used once per measurement. Only Apple Health summaries with one clear reading per day count. Missing values stay missing.</p>
        <Coverage period={current} weeks={weeks} />
        <p className="small soft">Previous period</p>
        <Coverage period={previous} weeks={weeks} />
        <p>Recording habits, devices and routines can change. Seven pairs is a display minimum. These counts can’t establish cause or predict what will happen next.</p>
      </details>
      {save ? <VisitQuestions memberId={memberId} close={() => setSave(false)} newTitle="Discuss daily patterns"
        initial={[`${q.title} In ${total} pairs of days (${longDate(current.start)} – ${longDate(current.end)}), ${q.context} I recorded ${summary(q, current)}. What else could explain this, and what would be useful to track?`]} /> :
        <Button icon="visits" size="sm" onClick={() => setSave(true)}>Save a visit question</Button>}
    </div>
  </>;
}

export function Patterns({ list, memberId }: { list: LabSeries[]; memberId: string }) {
  const { status } = useApp();
  const [q, choose] = useState<Question>(questions[0]);
  const [weeks, setWeeks] = useState<Weeks>(8);
  const result = useMemo(() => personalComparison(list, q, weeks), [list, q, weeks]);
  return <section className="patterns" aria-label="Personal patterns">
    <div className="pattern-questions" role="group" aria-label="Choose a question">
      {questions.map(option => <button type="button" key={option.id} aria-pressed={q === option}
        onClick={() => choose(option)}>
        <Icon name={option.id === "pulse" ? "heart" : option.id === "walk" ? "moon" : "sun"} size={21} />
        {option.title}
      </button>)}
    </div>
    <div className="pattern-report">
      <header>
        <h2>Same weekday, one week apart</h2>
        <Segmented label="Comparison period" value={String(weeks)} onChange={value => setWeeks(Number(value) as Weeks)}
          options={[4, 8, 12].map(n => ({ value: String(n), label: n + " weeks" }))} size="sm" />
      </header>
      {result && result.current.pairs.length >= minimumPairs ?
        <Findings key={q.id + weeks} q={q} weeks={weeks} memberId={memberId} {...result} /> :
        <div className="pattern-insufficient" role="status">
          <h3>More matching days needed</h3>
          <p>Haven needs at least {minimumPairs} pairs of days with both {metrics[q.x].name.toLowerCase()} and {metrics[q.y].name.toLowerCase()} from Apple Health. It compares the same day of the week in consecutive weeks.{q.offset ? " Sleep is recorded the following morning." : ""}</p>
          {result && <><p>{dates(result.current)}</p><Coverage period={result.current} weeks={weeks} /></>}
          {!status.sample && <a className="trend-link" href={href("/add", { member: memberId })}>Add Apple Health records <Icon name="arrowRight" size={16} /></a>}
        </div>}
    </div>
  </section>;
}
