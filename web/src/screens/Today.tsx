// Today: the owner's sketch. A date, a gentle line, the family, the ask box, four doors.
// Below the fold, for the person chosen: recent results, medicines, the next visit, and
// anything to discuss with the doctor.

import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { api } from "../api/client";
import type { HealthRecord, Overview, Visit } from "../api/types";
import { FOCUS_ASK_EVENT } from "../app/Frame";
import { useApp } from "../app/state";
import { Avatar, AvatarRow } from "../components/Avatar";
import { RangeBar } from "../components/Charts";
import { Icon, type IconName } from "../components/Icon";
import { Button, EmptyState, ErrorNote } from "../components/ui";
import { MemberDialog } from "./Family";
import { labTitle, medName } from "../lib/labels";
import { AttachButton, AttachmentChips, droppedFiles, pastedFiles, setHandoff, useChatAttachments, whoseRecords } from "../components/Attach";
import {
  dayLine,
  firstName,
  flagWords,
  doseLine,
  isDiscuss,
  isLockedNow,
  isoDate,
  possessive,
  recordValue,
  relativeDay,
  relativeDayInline,
  shortDate,
  today,
} from "../lib/format";
import { dedupeMedicines, foldSameAs } from "../lib/merge";
import { errorWords, useResource } from "../lib/hooks";
import { href, navigate } from "../lib/router";

const LINES = [
  "A little care goes a long way.",
  "Small steps, every day.",
  "Looking after each other.",
  "Rest is part of the work.",
  "Questions are always welcome here.",
  "One thing at a time.",
  "Caring for them, and for you.",
];

function lineForToday(): string {
  const d = today();
  const start = new Date(d.getFullYear(), 0, 0);
  const dayOfYear = Math.floor((d.getTime() - start.getTime()) / 86_400_000);
  return LINES[dayOfYear % LINES.length]!;
}

const TODAY_DROP = "haven:today-drop";

function AskBox({ memberId }: { memberId: string | null }) {
  const [text, setText] = useState("");
  const [over, setOver] = useState(false);
  const ref = useRef<HTMLTextAreaElement>(null);
  const { focus } = useApp();
  const att = useChatAttachments(focus);

  useEffect(() => {
    const on = () => ref.current?.focus();
    window.addEventListener(FOCUS_ASK_EVENT, on);
    return () => window.removeEventListener(FOCUS_ASK_EVENT, on);
  }, []);
  // Files dropped anywhere on Today join the question (QA: a drop outside the box did nothing).
  useEffect(() => {
    const on = (e: Event) => {
      const files = (e as CustomEvent<File[]>).detail;
      if (files?.length) {
        void att.add(files);
        ref.current?.focus();
      }
    };
    window.addEventListener(TODAY_DROP, on);
    return () => window.removeEventListener(TODAY_DROP, on);
  }, [att.add]); // eslint-disable-line react-hooks/exhaustive-deps

  const send = () => {
    const q = text.trim();
    if (att.busy) return;
    const ready = att.items.filter((x) => x.state === "ready");
    if (!q && !ready.length) {
      ref.current?.focus();
      return;
    }
    // The photos and files go with the question into the conversation it opens.
    setHandoff(ready);
    navigate("/ask", q ? { q, member: memberId, send: "1" } : { member: memberId });
  };
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      send();
    }
  };
  const who = focus ? (focus.relation?.toLowerCase() === "me" ? "you" : firstName(focus.name)) : "anyone";
  return (
    <form
      className={`today-ask${over ? " is-over" : ""}`}
      onSubmit={(e) => {
        e.preventDefault();
        send();
      }}
      onDragOver={(e) => {
        if (e.dataTransfer.types.includes("Files")) {
          e.preventDefault();
          setOver(true);
        }
      }}
      onDragLeave={(e) => e.currentTarget === e.target && setOver(false)}
      onDrop={(e) => {
        const files = droppedFiles(e);
        if (!files.length) return;
        e.preventDefault();
        e.stopPropagation();
        setOver(false);
        void att.add(files);
      }}
    >
      <label htmlFor="today-ask" className="today-ask-label">
        What's on your mind?
      </label>
      <textarea
        id="today-ask"
        ref={ref}
        rows={2}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={onKey}
        onPaste={(e) => {
          const files = pastedFiles(e);
          if (files.length) {
            e.preventDefault();
            void att.add(files);
          }
        }}
        placeholder={`Ask about symptoms, results, or anything health related for ${who}…`}
      />
      <AttachmentChips items={att.items} onRemove={att.remove} />
      <div className="today-ask-foot">
        <AttachButton onFiles={(f) => void att.add(f)} />
        <span className="today-ask-hint">
          <Icon name="lock" size={12} strokeWidth={1.8} /> Uses {whoseRecords(focus)} records. Stays on this Mac.
        </span>
        <button type="submit" className="send-btn" aria-label="Ask" disabled={(!text.trim() && !att.items.some((x) => x.state === "ready")) || att.busy}>
          <Icon name="send" size={18} strokeWidth={2} />
        </button>
      </div>
    </form>
  );
}

const DOORS: { label: string; icon: IconName; to: string }[] = [
  { label: "Understand results", icon: "flask", to: "/health" },
  { label: "Health trends", icon: "trend", to: "/health?kind=vital" },
  { label: "Prepare for a visit", icon: "visits", to: "/visits?new=1" },
  { label: "Add a record", icon: "plus", to: "/add" },
];

function Section({ title, action, children }: { title: string; action?: { label: string; href: string }; children: React.ReactNode }) {
  return (
    <section className="today-section">
      <header>
        <h2>{title}</h2>
        {action ? (
          <a className="link-quiet" href={action.href}>
            {action.label}
          </a>
        ) : null}
      </header>
      {children}
    </section>
  );
}

function ResultRow({ r }: { r: HealthRecord }) {
  const { openPanel } = useApp();
  const discuss = isDiscuss(r.flag);
  return (
    <li>
      <button type="button" className="result-row" onClick={() => openPanel({ kind: "record", id: r.id, label: r.title })}>
        <span className="result-row-name">
          <span>{labTitle(r)}</span>
          <span className="soft small">{shortDate(r.occurred_at)}</span>
        </span>
        <span className={`result-row-value num${discuss ? " is-discuss" : ""}`}>{recordValue(r)}</span>
        <span className="result-row-bar">
          {r.value_num != null && (r.ref_low != null || r.ref_high != null) ? (
            <RangeBar value={r.value_num} low={r.ref_low} high={r.ref_high} flag={r.flag} unit={r.unit} />
          ) : (
            <span className="soft small">{r.flag === "normal" ? "As expected" : ""}</span>
          )}
        </span>
      </button>
    </li>
  );
}

function VisitCard({ v, showWho }: { v: Visit; showWho?: boolean }) {
  const { memberById } = useApp();
  const who = showWho ? memberById(v.member_id) : undefined;
  const days = relativeDay(v.visit_date);
  return (
    <a className="visit-card" href={href(`/visits/${v.id}`)}>
      <span className="visit-card-date">
        <span className="visit-card-month">{shortDate(v.visit_date).split(" ")[0]}</span>
        <span className="visit-card-day num">{(v.visit_date ?? "").slice(8, 10).replace(/^0/, "")}</span>
      </span>
      <span className="visit-card-text">
        <strong>{v.title}</strong>
        {who ? (
          <span className="visit-card-who">
            <Avatar member={who} size={18} />
            For {who.relation?.toLowerCase() === "me" ? "you" : firstName(who.name)}
          </span>
        ) : null}
        <span className="soft">
          {[v.clinician, v.clinician ? relativeDayInline(v.visit_date) : days].filter(Boolean).join(", ")}
        </span>
        <span className="visit-card-cta">{v.brief_md ? "Open the brief" : "Prepare the brief"}</span>
      </span>
    </a>
  );
}

function Below({ memberId }: { memberId: string }) {
  const { memberById } = useApp();
  const member = memberById(memberId);
  const ov = useResource<Overview>((s) => api.overview(memberId, s), [memberId]);
  const visits = useResource<Visit[]>(() => api.visits(memberId), [memberId]);
  const familyVisits = useResource<Visit[]>(() => api.visits(), []);
  const name = member ? (member.relation?.toLowerCase() === "me" ? "you" : firstName(member.name)) : "";

  const discuss = useMemo(() => {
    const items: { id: string; text: string; sub: string; record?: HealthRecord }[] = [];
    // Only the latest result of each kind counts; an old flag that has since settled does not.
    // Home readings (typed or from Apple Health) count too: a blood sugar of 250 is worth raising.
    for (const r of dedupeByTitle([...(ov.data?.recent_labs ?? []), ...Object.values(ov.data?.vitals ?? {})])) {
      if (isDiscuss(r.flag)) {
        items.push({ id: r.id, text: labTitle(r), sub: `${recordValue(r)}. ${flagWords(r.flag)}.`, record: r });
      }
    }
    const v = visits.data?.find((x) => x.questions?.length);
    for (const q of v?.questions ?? []) {
      items.push({ id: q, text: q, sub: "Saved for the next visit" });
    }
    return items;
  }, [ov.data, visits.data]);

  if (isLockedNow(member)) {
    return (
      <div className="today-below">
        <EmptyState icon="lock" title={`${possessive(firstName(member!.name))} profile is locked`} action={<Button onClick={() => navigate(`/family/${member!.id}`)}>Unlock</Button>}>
          <p>Unlock it to see results, medicines and visits here.</p>
        </EmptyState>
      </div>
    );
  }
  if (ov.error) {
    return (
      <div className="today-below">
        <ErrorNote message={errorWords(ov.error)} onRetry={ov.reload} />
      </div>
    );
  }
  if (!ov.data) return <div className="today-below today-below-loading" aria-hidden="true" />;

  const o = ov.data;
  const soonest = (list: Visit[]) =>
    list.filter((v) => (v.visit_date ?? "") >= isoDate(today())).sort((a, b) => (a.visit_date ?? "").localeCompare(b.visit_date ?? ""))[0];
  const upcoming = soonest(visits.data ?? []) ?? o.upcoming_visit ?? null;
  // Nothing booked for this person: the family's next visit is still worth seeing here.
  const familyNext = upcoming ? null : soonest(familyVisits.data ?? []) ?? null;
  // Lab results first; with none yet, the latest home measurements.
  const vitals = Object.values(o.vitals).sort((a, b) => (b.occurred_at ?? "").localeCompare(a.occurred_at ?? ""));
  const onlyVitals = o.recent_labs.length === 0 && vitals.length > 0;
  const labs = (onlyVitals ? vitals : dedupeByTitle(o.recent_labs)).slice(0, 5);
  const total = Object.values(o.counts).reduce((s, n) => s + n, 0);
  const empty = labs.length === 0 && o.medications.length === 0 && !upcoming && total === 0;

  if (empty) {
    return (
      <div className="today-below">
        <EmptyState
          icon="records"
          title={`Nothing here yet for ${name}`}
          action={
            <Button variant="primary" icon="plus" onClick={() => navigate("/add", { member: memberId })}>
              Add a record
            </Button>
          }
        >
          <p>Add a lab report, an Apple Health export or a photo of a prescription, and results, medicines and visits will show up here.</p>
        </EmptyState>
      </div>
    );
  }

  return (
    <div className="today-below">
      <div className="today-grid">
        <Section
          title={onlyVitals ? "Recent measurements" : "Recent results"}
          action={onlyVitals ? { label: "Trends", href: href("/health", { member: memberId, kind: "vital" }) } : { label: "All results", href: href("/health", { member: memberId }) }}
        >
          {labs.length ? (
            <ul className="result-list">
              {labs.map((r) => (
                <ResultRow key={r.id} r={r} />
              ))}
            </ul>
          ) : (
            <p className="soft">No results yet. Lab reports you add show up here.</p>
          )}
        </Section>

        <div className="today-side">
          <Section title="Next visit" action={{ label: "Visits", href: "#/visits" }}>
            {upcoming ? (
              <VisitCard v={upcoming} />
            ) : familyNext ? (
              <VisitCard v={familyNext} showWho />
            ) : (
              <a className="quiet-card" href={href("/visits", { new: "1", member: memberId })}>
                <Icon name="calendarPlus" size={20} />
                <span>
                  <strong>Nothing booked</strong>
                  <span className="soft">Add a visit and Haven will help you prepare.</span>
                </span>
              </a>
            )}
          </Section>

          <Section title="Medicines" action={{ label: "All medicines", href: href("/medicines", { member: memberId }) }}>
            {o.medications.length ? (
              <ul className="med-mini">
                {dedupeMedicines(foldSameAs(o.medications).shown).map((m) => (
                  <li key={m.id}>
                    <span className="med-mini-icon" aria-hidden="true">
                      <Icon name="medicines" size={16} />
                    </span>
                    <span>
                      <strong>{medName(m.title).name}</strong>
                      <span className="soft small">
                        {doseLine(m.detail)}
                      </span>
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="soft">No medicines recorded.</p>
            )}
          </Section>
        </div>
      </div>

      <Section title="To discuss with your doctor">
        {discuss.length ? (
          <ul className="discuss-list">
            {discuss.map((d, i) => (
              <li key={`${i}-${d.id}`}>
                {d.record ? <span className="discuss-mark" aria-hidden="true" /> : <Icon name="question" size={16} className="discuss-q" />}
                <span className="discuss-text">
                  <strong>{d.text}</strong>
                  <span className="soft small">{d.sub}</span>
                </span>
                {d.record ? (
                  <Button size="sm" variant="quiet" onClick={() => navigate("/ask", { member: memberId, q: `Can you explain ${member?.relation?.toLowerCase() === "me" ? "my" : possessive(firstName(member?.name))} ${d.record!.title} result of ${recordValue(d.record!)}?`, send: "1" })}>
                    Ask about this
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
        ) : (
          <p className="soft discuss-none">
            <Icon name="checkCircle" size={16} /> Nothing flagged right now. Results outside the usual range will appear here, along with questions you save.
          </p>
        )}
      </Section>
    </div>
  );
}

function dedupeByTitle(rs: HealthRecord[]): HealthRecord[] {
  const seen = new Set<string>();
  return rs.filter((r) => (seen.has(r.title) ? false : (seen.add(r.title), true)));
}

export function Today() {
  const { members, membersLoaded, focusId, setFocusId, refreshMembers } = useApp();
  const [adding, setAdding] = useState(false);
  const d = today();

  return (
    <div
      className="today"
      onDragOver={(e) => {
        if (e.dataTransfer.types.includes("Files")) e.preventDefault();
      }}
      onDrop={(e) => {
        const files = droppedFiles(e);
        if (!files.length) return;
        e.preventDefault();
        window.dispatchEvent(new CustomEvent(TODAY_DROP, { detail: files }));
      }}
    >
      <section className="today-hero">
        <p className="today-date">{dayLine(d)}</p>
        <h1 className="today-line">{lineForToday()}</h1>

        {membersLoaded && members.length === 0 ? (
          <div className="today-nobody">
            <p>Add yourself first, then the people you care for.</p>
            <Button variant="primary" icon="plus" onClick={() => setAdding(true)}>
              Add yourself
            </Button>
          </div>
        ) : (
          <AvatarRow members={members} value={focusId} onChange={setFocusId} onAdd={() => setAdding(true)} />
        )}

        <AskBox memberId={focusId} />

        <nav className="doors" aria-label="Shortcuts">
          {DOORS.map((door) => (
            <a key={door.label} className="door" href={`#${door.to}${door.to.includes("?") ? "&" : "?"}member=${focusId ?? ""}`}>
              <Icon name={door.icon} size={17} />
              {door.label}
            </a>
          ))}
        </nav>
      </section>

      {focusId ? <Below memberId={focusId} /> : null}

      <MemberDialog
        open={adding}
        onClose={() => setAdding(false)}
        onSaved={async (m) => {
          await refreshMembers();
          setFocusId(m.id);
          setAdding(false);
        }}
        first={members.length === 0}
      />
    </div>
  );
}

