// The side panel that opens from any source chip or record row, and the document viewer.

import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { api, fileUrl, previewUrl } from "../api/client";
import type { HealthRecord, RecordCreate, Reference } from "../api/types";
import { useApp } from "../app/state";
import { KIND_WORDS, firstName, flagWords, frequencyWords, present, isDiscuss, longDate, possessive, rangeText, recordValue } from "../lib/format";
import { errorWords, toApiError, useResource } from "../lib/hooks";
import { navigate } from "../lib/router";
import { Markdown } from "./Answer";
import { labTitle } from "../lib/labels";
import { ExternalLink } from "./ExternalLink";
import { Avatar } from "./Avatar";
import { RangeBar } from "./Charts";
import { Icon, KIND_ICON } from "./Icon";
import { Button, ErrorNote, IconButton, Loading, Select, Sheet } from "./ui";

const SOURCE_WORDS: { [k: string]: string } = {
  apple_health: "Apple Health",
  fhir: "Patient portal",
  ccda: "Patient portal",
  pdf: "PDF",
  image: "Photo",
  dicom: "Scan",
  text: "Note",
  manual: "Typed in Haven",
};

export function sourceWords(source: string): string {
  return SOURCE_WORDS[source] ?? "File";
}

// Internal working fields, shown elsewhere in plain words or not at all.
const DETAIL_SKIP = new Set([
  "raw", "fhir", "id", "source_id", "history", "updates", "changes", "evidence", "review_reason", "read_from", "ocr", "rotate", "draft",
  "second_look", "box", "possible_conditions", "family_history", "ruled_out", "range_band", "range_label", "printed_date", "date_guess",
  "picture", "certainty", "change", "reactions", "diastolic", "value2",
]);

function humanKey(k: string): string {
  const s = k.replace(/_/g, " ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function DetailList({ detail }: { detail: { [k: string]: unknown } }) {
  const rows = Object.entries(detail).filter(
    ([k, v]) => !DETAIL_SKIP.has(k) && (typeof v === "string" ? present(v) !== null : typeof v === "number" || typeof v === "boolean"),
  );
  if (!rows.length) return null;
  return (
    <dl className="kv">
      {rows.map(([k, v]) => (
        <div key={k}>
          <dt>{humanKey(k)}</dt>
          <dd>{typeof v === "boolean" ? (v ? "Yes" : "No") : k === "frequency" ? frequencyWords(String(v)) : String(v)}</dd>
        </div>
      ))}
    </dl>
  );
}

export function RecordView({ record, onOpenFile }: { record: HealthRecord; onOpenFile: (id: string, name: string) => void }) {
  const { memberById } = useApp();
  const member = memberById(record.member_id);
  const value = recordValue(record);
  const discuss = isDiscuss(record.flag);
  const readByHaven = record.confidence != null && record.confidence < 1 && !record.reviewed;
  return (
    <div className="record-view">
      <div className="record-view-meta">
        <span className="tag">
          <Icon name={KIND_ICON[record.kind] ?? "document"} size={13} />
          {KIND_WORDS[record.kind].one}
        </span>
        {member ? (
          <span className="record-view-who">
            <Avatar member={member} size={20} />
            {member.name}
          </span>
        ) : null}
        {record.occurred_at ? <span className="soft">{longDate(record.occurred_at)}</span> : null}
      </div>

      {value ? (
        <div className={`record-view-value${discuss ? " is-discuss" : ""}`}>
          <span className="num big-value">{value}</span>
          {record.flag ? <span className="flag-words">{flagWords(record.flag)}</span> : null}
        </div>
      ) : null}
      {record.value_num != null && (record.ref_low != null || record.ref_high != null) ? (
        <div className="record-view-range">
          <RangeBar value={record.value_num} low={record.ref_low} high={record.ref_high} flag={record.flag} unit={record.unit} showLabels />
          <p className="soft small">Usual range {rangeText(record.ref_low, record.ref_high, record.unit)}</p>
        </div>
      ) : record.ref_text ? (
        <p className="soft small">Usual range: {record.ref_text}</p>
      ) : null}

      {record.summary ? <p className="record-view-summary">{record.summary}</p> : null}
      {historyLines(record.detail).map((line) => (
        <p key={line} className="soft small record-view-history">{line}</p>
      ))}
      {documentNotes(record.detail).map((line) => (
        <p key={line} className="soft small record-view-possible">{line}</p>
      ))}
      <DetailList detail={record.detail} />

      {readByHaven ? (
        <p className="read-by-haven">
          <Icon name="info" size={16} />
          Haven read this from a document. Check it against the original before relying on it.
        </p>
      ) : null}

      <dl className="kv kv-quiet">
        {record.provider ? (
          <div>
            <dt>From</dt>
            <dd>{record.provider}</dd>
          </div>
        ) : null}
        <div>
          <dt>Source</dt>
          <dd>{sourceWords(record.source)}</dd>
        </div>
        {record.status && record.status !== "unknown" ? (
          <div>
            <dt>Status</dt>
            <dd>{humanKey(record.status)}</dd>
          </div>
        ) : null}
      </dl>

      {record.held ? (
        // The page attached in chat, or anything still waiting for review: open its review.
        <p className="read-by-haven">
          <Icon name="info" size={16} />
          <span>
            Not in the records yet: Haven read it and is waiting for you to check what it read.{" "}
            {record.import_id ? (
              <a href={`#/add/review/${record.import_id}`} className="link-quiet">
                Check what Haven read
              </a>
            ) : null}
          </span>
        </p>
      ) : null}
      <div className="record-view-actions">
        {record.file_id ? (
          <Button icon="document" onClick={() => onOpenFile(record.file_id!, record.title)}>
            Open the original
          </Button>
        ) : null}
        {record.kind === "lab" || record.kind === "vital" ? (
          <Button
            variant="quiet"
            icon="trend"
            onClick={() => navigate(`/health/${encodeURIComponent(record.code || record.title.toLowerCase())}`, { member: record.member_id, kind: record.kind })}
          >
            See the trend
          </Button>
        ) : null}
        <Button
          variant="quiet"
          icon="ask"
          onClick={() => navigate("/ask", { member: record.member_id, q: `What does my ${record.title} ${record.kind === "lab" ? "result" : "record"} from ${longDate(record.occurred_at)} mean?` })}
        >
          Ask about this
        </Button>
      </div>
      {record.held ? null : <RecordActions record={record} />}
    </div>
  );
}

/** Edit, move to someone else, or delete one record. */
function RecordActions({ record }: { record: HealthRecord }) {
  const { members, memberById, openQuickAdd, openPanel, toast, dataChanged } = useApp();
  const [mode, setMode] = useState<"idle" | "move" | "delete">("idle");
  const others = members.filter((m) => m.id !== record.member_id);
  const [to, setTo] = useState(others[0]?.id ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const whose = (id: string) => {
    const m = memberById(id);
    return m ? (m.relation?.toLowerCase() === "me" ? "your" : possessive(firstName(m.name))) : "their";
  };
  const run = async (f: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await f();
    } catch (e) {
      setError(errorWords(toApiError(e)));
    } finally {
      setBusy(false);
    }
  };
  const move = () =>
    run(async () => {
      const from = record.member_id;
      await api.updateRecord(record.id, { member_id: to });
      dataChanged();
      openPanel(null);
      toast(`Moved to ${whose(to)} records`, {
        label: "Undo",
        run: () => void api.updateRecord(record.id, { member_id: from }).then(dataChanged, () => toast("Haven could not move it back.")),
      });
    });
  const remove = () =>
    run(async () => {
      await api.deleteRecord(record.id);
      dataChanged();
      openPanel(null);
      // Undo puts a typed-in record back as it was; an imported one comes back by importing
      // its file again, so it is not offered there.
      const again: RecordCreate | null =
        record.source === "manual"
          ? {
              member_id: record.member_id, kind: record.kind, title: record.title, summary: record.summary, occurred_at: record.occurred_at,
              ended_at: record.ended_at, status: record.status, value_num: record.value_num, value_text: record.value_text, unit: record.unit,
              ref_low: record.ref_low, ref_high: record.ref_high, ref_text: record.ref_text, detail: record.detail, provider: record.provider,
            }
          : null;
      toast(
        "Deleted",
        again ? { label: "Undo", run: () => void api.createRecord(again).then(dataChanged, () => toast("Haven could not bring it back.")) } : undefined,
      );
    });

  return (
    <div className="record-manage">
      {mode === "idle" ? (
        <div className="record-manage-row">
          <Button size="sm" variant="quiet" icon="pencil" onClick={() => { openPanel(null); openQuickAdd({ kind: "note", record }); }}>
            Edit
          </Button>
          {others.length ? (
            <Button size="sm" variant="quiet" icon="person" onClick={() => setMode("move")}>
              Move to another person
            </Button>
          ) : null}
          <Button size="sm" variant="quiet" icon="trash" onClick={() => setMode("delete")}>
            Delete
          </Button>
        </div>
      ) : mode === "move" ? (
        <div className="record-manage-confirm" role="group" aria-label="Move this record">
          <label htmlFor="move-to">Move to</label>
          <Select id="move-to" value={to} onChange={(e) => setTo(e.target.value)}>
            {others.map((m) => (
              <option key={m.id} value={m.id}>{m.name}</option>
            ))}
          </Select>
          <Button size="sm" variant="primary" busy={busy} disabled={!to} onClick={() => void move()}>Move</Button>
          <Button size="sm" variant="quiet" disabled={busy} onClick={() => setMode("idle")}>Cancel</Button>
        </div>
      ) : (
        <div className="record-manage-confirm" role="group" aria-label="Delete this record">
          <span>
            Delete this record from {whose(record.member_id)} records?
            {record.source === "manual" ? "" : " The file it came from stays in Haven."}
          </span>
          <Button size="sm" variant="danger" busy={busy} onClick={() => void remove()}>Delete</Button>
          <Button size="sm" variant="quiet" disabled={busy} onClick={() => setMode("idle")}>Cancel</Button>
        </div>
      )}
      {error ? <p className="field-hint field-hint-error" role="alert">{error}</p> : null}
    </div>
  );
}

function ReferenceView({ id }: { id: string }) {
  const ref = useResource<Reference>((s) => api.reference(id, s), [id]);
  if (ref.loading) return <Loading>Opening the reference…</Loading>;
  if (ref.error || !ref.data) {
    return (
      <div className="record-view">
        <p>
          This is background reading Haven keeps on this Mac, used to explain things in plain words. It could not be opened just now.
        </p>
        <ErrorNote message={errorWords(ref.error)} onRetry={ref.reload} />
      </div>
    );
  }
  return (
    <div className="record-view">
      <p className="soft small">
        From {ref.data.source}
        {ref.data.updated ? `, updated ${longDate(ref.data.updated)}` : ""}. Kept on this Mac.
      </p>
      <Markdown md={ref.data.summary_md} ctx={null} />
      {ref.data.url ? <ExternalLink url={ref.data.url} /> : null}
      {/National Library of Medicine|Source:/i.test(ref.data.summary_md) ? null : (
        <p className="soft small ref-attribution">
          {/medlineplus/i.test(ref.data.source) ? "Source: MedlinePlus, National Library of Medicine." : `Source: ${ref.data.source}.`}
        </p>
      )}
    </div>
  );
}

/** Mounted once in the frame: shows whatever `openPanel` was given. */
export function SidePanel() {
  const { panel, openPanel } = useApp();
  const [file, setFile] = useState<{ id: string; name: string } | null>(null);
  const rec = useResource<HealthRecord | null>(
    (s) => (panel?.kind === "record" ? api.record(panel.id, s) : Promise.resolve(null)),
    [panel?.kind, panel?.id],
  );
  const close = () => openPanel(null);
  // Back, or going anywhere else, closes the panel and its scrim (QA).
  useEffect(() => {
    if (!panel) return;
    const on = () => {
      setFile(null);
      openPanel(null);
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, [panel, openPanel]);
  const title = panel?.kind === "ref" ? panel.label ?? "Reference" : rec.data ? labTitle(rec.data) : panel?.label ?? "Record";
  return (
    <>
      <Sheet open={!!panel && !file} onClose={close} title={title}>
        {panel?.kind === "ref" ? (
          <ReferenceView id={panel.id} />
        ) : rec.loading ? (
          <Loading>Opening the record…</Loading>
        ) : rec.error ? (
          <ErrorNote message={errorWords(rec.error)} onRetry={rec.reload} />
        ) : rec.data ? (
          <RecordView record={rec.data} onOpenFile={(id, name) => setFile({ id, name })} />
        ) : null}
      </Sheet>
      {file ? <DocumentViewer fileId={file.id} name={file.name} record={rec.data ?? null} onClose={() => setFile(null)} /> : null}
    </>
  );
}

// ---------------------------------------------------------------- document viewer

/** A document's preview, or a document icon when there is none (Word, text, C-CDA…). */
export function Thumb({ fileId, size = 17, lazy }: { fileId: string; size?: number; lazy?: boolean }) {
  const [failed, setFailed] = useState(false);
  if (failed) return <Icon name="document" size={size} />;
  return (
    <img
      src={previewUrl(fileId)}
      alt=""
      loading={lazy ? "lazy" : undefined}
      onError={() => setFailed(true)}
    />
  );
}

/** "The document mentions as possible: …": names a document only calls possible (importers'
 *  detail.possible_conditions). They are not conditions, so never shown as one. */
export function possibleLine(detail: { [k: string]: unknown } | undefined): string | null {
  return documentNotes(detail).join(" ") || null;
}

/** "Changed on December 8, 2026: dose from 500 mg to 1000 mg." from detail.history (vault). */
export function historyLines(detail: { [k: string]: unknown } | undefined): string[] {
  const h = detail?.history;
  if (!Array.isArray(h)) return [];
  return h
    .map((e: { at?: string; changes?: { [f: string]: [unknown, unknown] } }) => {
      const parts = Object.entries(e?.changes ?? {}).map(([f, [from, to]]) => {
        const name = f.replace(/^detail\./, "").replace(/_num$|_text$/, "").replace(/_/g, " ");
        return `${name} from ${from ?? "nothing"} to ${to ?? "nothing"}`;
      });
      return parts.length ? `Changed on ${longDate(e.at ?? "")}: ${parts.join(", ")}.` : "";
    })
    .filter(Boolean);
}

/** What a document says that is not the person's own condition: possible, in the family, ruled out. */
export function documentNotes(detail: { [k: string]: unknown } | undefined): string[] {
  const list = (v: unknown) => (Array.isArray(v) ? v : typeof v === "string" ? [v] : []).map((x) => String(x).trim()).filter(Boolean);
  const out: string[] = [];
  const possible = list(detail?.possible_conditions);
  const family = list(detail?.family_history);
  const ruled = list(detail?.ruled_out);
  if (possible.length) out.push(`The document mentions as possible: ${possible.join(", ")}.`);
  if (family.length) out.push(`In the family: ${family.join(", ")}.`);
  if (ruled.length) out.push(`Ruled out: ${ruled.join(", ")}.`);
  return out;
}

export function DocumentViewer({
  fileId,
  name,
  onClose,
  note,
  record,
}: {
  fileId: string;
  name: string;
  onClose: () => void;
  note?: string | null;
  /** The record the document belongs to: whose, when and what it says (QA pass 5). */
  record?: HealthRecord | null;
}) {
  const { memberById } = useApp();
  const [zoom, setZoom] = useState(1);
  const [text, setText] = useState<string | null>(null);
  const [showText, setShowText] = useState(true);
  useEffect(() => {
    const ac = new AbortController();
    setText(null);
    api
      .fileInfo(fileId, ac.signal)
      .then((info) => (info.has_text ? api.fileText(fileId, ac.signal) : null))
      .then((t) => t && setText(t.text?.trim() || null))
      .catch(() => {}); // no text: the picture alone
    return () => ac.abort();
  }, [fileId]);
  const who = record ? memberById(record.member_id) : null;
  const firstLine = record?.summary?.split(/\n|(?<=\.)\s/)[0]?.trim() || null;
  const about = [who?.name, record?.occurred_at ? longDate(record.occurred_at) : null, firstLine].filter(Boolean).join(", ");
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [brightness, setBrightness] = useState(100);
  const [contrast, setContrast] = useState(100);
  const [invert, setInvert] = useState(false);
  const [failed, setFailed] = useState(false);
  const drag = useRef<{ x: number; y: number; px: number; py: number } | null>(null);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    rootRef.current?.focus();
    const on = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "+" || e.key === "=") setZoom((z) => Math.min(6, z * 1.25));
      if (e.key === "-") setZoom((z) => Math.max(0.5, z / 1.25));
      if (e.key === "0") {
        setZoom(1);
        setPan({ x: 0, y: 0 });
      }
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, [onClose]);

  const onDown = (e: ReactPointerEvent) => {
    (e.target as Element).setPointerCapture?.(e.pointerId);
    drag.current = { x: e.clientX, y: e.clientY, px: pan.x, py: pan.y };
  };
  const onMove = (e: ReactPointerEvent) => {
    if (!drag.current) return;
    setPan({ x: drag.current.px + e.clientX - drag.current.x, y: drag.current.py + e.clientY - drag.current.y });
  };
  const reset = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
    setBrightness(100);
    setContrast(100);
    setInvert(false);
  };

  return (
    <div className="viewer" role="dialog" aria-modal="true" aria-label={`Viewing ${name}`} ref={rootRef} tabIndex={-1}>
      <header className="viewer-bar">
        <div className="viewer-title">
          <Icon name="document" size={18} />
          <span className="viewer-name">
            <span>{name}</span>
            {about ? <span className="viewer-about">{about}</span> : null}
          </span>
          {note ? <span className="viewer-note">{note}</span> : null}
        </div>
        <div className="viewer-tools">
          <IconButton icon="zoomOut" label="Zoom out" onClick={() => setZoom((z) => Math.max(0.5, z / 1.25))} />
          <span className="viewer-zoom num">{Math.round(zoom * 100)}%</span>
          <IconButton icon="zoomIn" label="Zoom in" onClick={() => setZoom((z) => Math.min(6, z * 1.25))} />
          <IconButton icon="fit" label="Fit to window" onClick={() => { setZoom(1); setPan({ x: 0, y: 0 }); }} />
          <span className="viewer-sep" />
          <label className="viewer-slider">
            <Icon name="sun" size={16} />
            <span className="sr-only">Brightness</span>
            <input type="range" min={40} max={200} value={brightness} onChange={(e) => setBrightness(Number(e.target.value))} />
          </label>
          <label className="viewer-slider">
            <Icon name="contrast" size={16} />
            <span className="sr-only">Contrast</span>
            <input type="range" min={40} max={250} value={contrast} onChange={(e) => setContrast(Number(e.target.value))} />
          </label>
          <button type="button" className={`viewer-toggle${invert ? " on" : ""}`} aria-pressed={invert} onClick={() => setInvert((v) => !v)}>
            <Icon name="invert" size={16} />
            Invert
          </button>
          <Button size="sm" variant="quiet" onClick={reset}>
            Reset
          </Button>
          <span className="viewer-sep" />
          {text ? (
            <button type="button" className={`viewer-toggle${showText ? " on" : ""}`} aria-pressed={showText} onClick={() => setShowText((v) => !v)}>
              <Icon name="document" size={16} />
              Text
            </button>
          ) : null}
                    <a className="btn btn-quiet btn-sm" href={fileUrl(fileId)} download={name}>
            <Icon name="download" size={16} />
            <span>Original</span>
          </a>
          <IconButton icon="close" label="Close viewer" onClick={onClose} />
        </div>
      </header>
      <div className="viewer-body">
      <div
        className="viewer-stage"
        onPointerDown={onDown}
        onPointerMove={onMove}
        onPointerUp={() => (drag.current = null)}
        onWheel={(e) => {
          if (!e.ctrlKey && !e.metaKey && Math.abs(e.deltaY) < 40) {
            setPan((p) => ({ x: p.x - e.deltaX, y: p.y - e.deltaY }));
            return;
          }
          setZoom((z) => Math.min(6, Math.max(0.5, z * (e.deltaY < 0 ? 1.1 : 0.9))));
        }}
      >
        {failed ? (
          <div className="viewer-missing">
            <p>There is no picture of this document to show yet.</p>
            <a className="btn btn-secondary btn-md" href={fileUrl(fileId)} download={name}>
              <Icon name="download" size={18} />
              <span>Save the original</span>
            </a>
          </div>
        ) : (
          <img
            src={previewUrl(fileId)}
            alt={`Page from ${name}`}
            draggable={false}
            onError={() => setFailed(true)}
            style={{
              transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
              filter: `brightness(${brightness}%) contrast(${contrast}%)${invert ? " invert(1)" : ""}`,
            }}
          />
        )}
      </div>
      {text && showText ? (
        // What Haven read from the document, beside the picture.
        <aside className="viewer-text" aria-label="The text of the document">
          <h2>What the document says</h2>
          <p className="viewer-text-body">{text}</p>
        </aside>
      ) : null}
      </div>
    </div>
  );
}
