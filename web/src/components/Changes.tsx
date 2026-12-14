import { useMemo, useState } from "react";
import { api } from "../api/client";
import type { HealthRecord, LabSeries } from "../api/types";
import { useApp } from "../app/state";
import { personalHistory, sinceReadings } from "../lib/changes";
import { KIND_WORDS, isDiscuss, isoDate, longDate, shortDate, today } from "../lib/format";
import { errorWords, useResource } from "../lib/hooks";
import { change, measured, type Reading } from "../lib/labs";
import { href } from "../lib/router";
import { FlagMark } from "./FlagMark";
import { Icon } from "./Icon";
import { ReadingDetails } from "./LabReview";
import { Button, ErrorNote, Loading, Select } from "./ui";
import "../styles/changes.css";

function shift(date: string, days: number) {
  const d = new Date(date);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

function Events({ memberId, since, through }: { memberId: string; since: string; through: string }) {
  const { openPanel } = useApp();
  const res = useResource(s => api.records({ member_id: memberId, limit: 50,
    kind: ["condition", "medication", "allergy", "immunization", "procedure", "encounter", "symptom", "note"],
    from: shift(since, 1), to: through }, s), [memberId, since, through]);
  if (res.error) return <ErrorNote message={errorWords(res.error)} onRetry={res.reload} />;
  if (!res.data) return <Loading>Checking the timeline…</Loading>;
  const rows = res.data.items.filter(r => r.member_id === memberId && r.occurred_at &&
    r.occurred_at.slice(0,10) > since && r.occurred_at.slice(0,10) <= through);
  return <section className="change-events">
    <h2>Also in the timeline</h2>
    {rows.length ? <ul>
      {rows.map((r: HealthRecord) => <li key={r.id}>
        <button type="button" onClick={() => openPanel({ kind: "record", id: r.id, label: r.title })}>
          <span>{shortDate(r.occurred_at)}</span>
          <strong>{r.title}</strong>
          <span>{KIND_WORDS[r.kind].one}{r.status === "stopped" ? " (stopped)" : ""}</span>
          <Icon name="chevronRight" size={17} />
        </button>
      </li>)}
    </ul> : <p className="soft">No other dated entries found for this period.</p>}
    <p className="small soft">{res.data.next_cursor && "Showing the 50 most recent entries. "}Dates reflect the records. A medicine entry may be a refill or an update.</p>
    <a className="trend-link" href={href("/records", { member: memberId })}>Open all records <Icon name="arrowRight" size={16} /></a>
  </section>;
}

function ChangedTest({ reading, list, memberId }: { reading: Reading; list: LabSeries[]; memberId: string }) {
  const [open, expand] = useState(false);
  const { series: s, point, prior } = reading;
  const span = personalHistory(reading);
  const delta = change(reading);
  return <li>
    <button type="button" className="change-row" aria-expanded={open} onClick={() => expand(!open)}>
      <span><strong>{s.title}</strong><small>{shortDate(point.date)}</small></span>
      <span><strong className="num">{measured(point, s.unit)}</strong><FlagMark point={point} /></span>
      <span>{reading.caution || (delta && prior ? <>
        {delta.words}<small>vs. {measured(prior, s.unit)} on {shortDate(prior.date)}</small>
      </> : prior ? "Check report wording" : "No earlier match")}</span>
      <span>{span ? <>
        {span.position === "Within" ? "Within earlier span" : span.position + " than all " + span.past.length + " earlier values"}
        <small>{span.position === "Within" ? span.past.length + " earlier results" : "Previous span"} · {measured(span.low, s.unit)}{span.low.value !== span.high.value && " to " + measured(span.high, s.unit)}</small>
      </> : <small>No comparable span</small>}</span>
      <Icon name={open ? "chevronDown" : "chevronRight"} size={18} />
    </button>
    {open && <ReadingDetails reading={reading} memberId={memberId} list={list} />}
  </li>;
}

export function Changes({ list, memberId }: { list: LabSeries[]; memberId: string }) {
  const end = isoDate(today());
  const [chosen, setChosen] = useState("");
  const [onlyFlagged, setOnlyFlagged] = useState(false);
  const anchors = useResource(async signal => {
    const [visits, encounters] = await Promise.all([api.visits(memberId),
      api.records({ member_id: memberId, kind: ["encounter"], limit: 25, to: end }, signal)]);
    return [
      ...visits.map(v => ({ id: v.member_id, date: v.visit_date, title: v.title })),
      ...encounters.items.map(r => ({ id: r.member_id, date: r.occurred_at?.slice(0, 10), title: r.title })),
    ].filter(v => v.id === memberId && v.date && v.date < end && /^\d{4}-\d{2}-\d{2}$/.test(v.date) &&
      Number.isFinite(Date.parse(v.date)) && shift(v.date, 0) === v.date).sort((a,b) => b.date!.localeCompare(a.date!));
  }, [memberId, end]);
  const since = chosen || anchors.data?.[0]?.date || shift(end, -365);
  const rows = useMemo(() => sinceReadings(list, since, end), [list, since, end]);
  const flagged = rows.filter(r => isDiscuss(r.point.flag));
  if (anchors.loading) return <Loading>Checking past visits…</Loading>;
  if (anchors.error) return <ErrorNote message={errorWords(anchors.error)} onRetry={anchors.reload} />;
  return <div className="changes">
    <div className="since-picker">
      <label>Compare since
        <Select value={since} onChange={e => { setChosen(e.target.value); setOnlyFlagged(false); }}>
          {Array.from(new Map(anchors.data?.map(a => [a.date!, a.title]))).map(([date, name]) =>
            <option key={date} value={date}>{longDate(date)} · {name}</option>)}
          {[30,90,365].map(days => <option key={days} value={shift(end,-days)}>Past {days} days</option>)}
        </Select>
      </label>
      <p className="soft small">Showing records dated {longDate(shift(since, 1))} through {longDate(end)}.</p>
    </div>
    <section>
      <header>
        <h2>Lab results</h2>
        {rows.length > 0 && <Button size="sm" aria-pressed={onlyFlagged} onClick={() => setOnlyFlagged(!onlyFlagged)}
          disabled={!flagged.length}>{onlyFlagged ? "Show all results" : `Show flagged (${flagged.length})`}</Button>}
      </header>
      <p className="soft">Each test’s latest result compared with its last reading on or before {longDate(since)}.</p>
      {rows.length ? <>
        <div className="change-table">
          <div className="change-head" aria-hidden="true"><span>Test</span><span>Latest</span><span>Change</span><span>Personal history</span></div>
          <ul>{(onlyFlagged && flagged.length ? flagged : rows).map((r, i) =>
            <ChangedTest key={since + (r.point.record_id ?? i)} reading={r} memberId={memberId} list={list} />)}</ul>
        </div>
        <p className="small soft">Personal history shows the lowest and highest of at least three comparable earlier readings. It can include flagged values. Use the lab’s reference range to check flags.</p>
      </> : <p>No dated lab results in this period. Choose an earlier date or open History.</p>}
    </section>
    <Events memberId={memberId} since={since} through={end} />
  </div>;
}
