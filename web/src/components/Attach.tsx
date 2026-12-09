// Adding a photo or file to a question, on Today and in Ask Haven. Photos go with the
// question (POST /api/upload, sent as attachments). Any other file is imported into the chosen
// person's records (POST /api/imports) so the answer can use it, and shows as a chip:
// "Added lab_report.pdf to Elena's records".

import { useCallback, useRef, useState, type ClipboardEvent, type DragEvent } from "react";
import { api } from "../api/client";
import type { Import, Member } from "../api/types";
import { firstName, possessive } from "../lib/format";
import { errorWords, toApiError } from "../lib/hooks";
import { Icon } from "./Icon";
import { IconButton } from "./ui";

export interface ChatAttachment {
  key: string;
  kind: "image" | "record";
  name: string;
  url: string | null; // local preview for photos
  file_id: string | null; // photos, once uploaded
  import_id: string | null; // other files, once handed to the importer
  state: "working" | "ready" | "failed";
  member: string; // "Elena's" / "your" / "the family's", fixed when added
  /** Why it failed or what it needs, in the server's words. */
  reason?: string | null;
  /** Handed to the importer, still being read (it can be sent with the question meanwhile). */
  reading?: boolean;
  /** Read, but nobody has checked what Haven read yet: the chip opens the review. */
  unchecked?: boolean;
}

const IMAGE_NAME = /\.(jpe?g|png|gif|webp|heic|heif)$/i;

export function isImage(f: File): boolean {
  return f.type.startsWith("image/") || IMAGE_NAME.test(f.name);
}

export function whoseRecords(m: Member | undefined | null): string {
  if (!m) return "the family's";
  return m.relation?.toLowerCase() === "me" ? "your" : possessive(firstName(m.name));
}

/** What a chip says. */
/** A record chip's state from its import, as the server sees it (QA: chips said "Added"
 *  while Haven was still reading, or before anyone had checked what it read). */
export function chipFromImport(imp: Import): Partial<ChatAttachment> {
  if (imp.status === "failed") return { state: "failed", reading: false, unchecked: false, reason: imp.message ?? null };
  if (imp.status === "queued" || imp.status === "reading") return { state: "ready", reading: true, unchecked: false, reason: null };
  if (imp.status === "needs_review" || imp.needs)
    return {
      state: "ready",
      reading: false,
      unchecked: imp.needs !== "member" && imp.needs !== "password",
      reason: imp.needs === "member" ? "Haven needs to know whose this is. See Add a record." : imp.needs === "password" ? "It needs its password. See Add a record." : null,
    };
  return { state: "ready", reading: false, unchecked: false, reason: null };
}

export function attachmentWords(a: ChatAttachment): string {
  if (a.kind === "image") return a.state === "failed" ? `${a.name} could not be attached` : a.state === "working" ? `Attaching ${a.name}…` : a.name;
  if (a.state === "failed") return a.reason ? `${a.name} was not added. ${a.reason}` : `${a.name} could not be added`;
  if (a.state === "working") return `Adding ${a.name}…`;
  if (a.reading) return `Reading ${a.name}…`;
  if (a.unchecked) return `${a.name}: read. Not yet checked: open to check`;
  if (a.reason) return `${a.name}: ${a.reason}`;
  return `Added ${a.name} to ${a.member} records`;
}

let seq = 0;

export function useChatAttachments(member: Member | undefined | null) {
  const [items, setItems] = useState<ChatAttachment[]>([]);
  const memberRef = useRef(member);
  memberRef.current = member;

  const update = (key: string, patch: Partial<ChatAttachment>) =>
    setItems((xs) => xs.map((x) => (x.key === key ? { ...x, ...patch } : x)));

  const add = useCallback(async (files: File[]) => {
    for (const f of files) {
      const m = memberRef.current;
      const image = isImage(f);
      const a: ChatAttachment = {
        key: `a${++seq}`,
        kind: image ? "image" : "record",
        name: f.name || (image ? "Photo" : "File"),
        url: image ? URL.createObjectURL(f) : null,
        file_id: null,
        import_id: null,
        state: "working",
        member: whoseRecords(m),
      };
      setItems((xs) => [...xs, a]);
      try {
        if (image) {
          const r = await api.upload(f);
          update(a.key, { file_id: r.file_id, state: "ready" });
        } else {
          const [imp] = await api.importFiles([f], m?.id ?? null);
          update(a.key, { import_id: imp?.id ?? null, state: "ready", reading: true });
          window.dispatchEvent(new Event("haven:imports-added"));
          // Say "Added" only once the importer has actually added it (QA: an empty PDF or
          // a program file showed as added).
          let cur = imp;
          const started = Date.now();
          while (cur && (cur.status === "queued" || cur.status === "reading") && !cur.needs && Date.now() - started < 120_000) {
            await new Promise((r) => setTimeout(r, 800));
            cur = await api.import(cur.id).catch(() => cur);
          }
          if (!cur) update(a.key, { state: "failed", reading: false, reason: null });
          else update(a.key, chipFromImport(cur));
        }
      } catch (e) {
        update(a.key, { state: "failed", reason: errorWords(toApiError(e)) });
      }
    }
  }, []);

  const remove = useCallback((key: string) => setItems((xs) => xs.filter((x) => x.key !== key)), []);
  const clear = useCallback(() => setItems([]), []);
  return { items, setItems, add, remove, clear, busy: items.some((x) => x.state === "working") };
}

/** Files from a paste (screenshots, copied files). */
export function pastedFiles(e: ClipboardEvent): File[] {
  return Array.from(e.clipboardData?.files ?? []);
}

/** Files from a drop, or [] for a drag that carries none. */
export function droppedFiles(e: DragEvent): File[] {
  return Array.from(e.dataTransfer?.files ?? []);
}

/** The round "+" next to the question box. */
export function AttachButton({ onFiles, disabled }: { onFiles: (files: File[]) => void; disabled?: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <button
        type="button"
        className="attach-btn"
        aria-label="Add a photo or file"
        title="Add a photo or file"
        disabled={disabled}
        onClick={() => input.current?.click()}
      >
        <Icon name="plus" size={18} strokeWidth={2} />
      </button>
      <input
        ref={input}
        type="file"
        hidden
        multiple
        onChange={(e) => {
          onFiles(Array.from(e.target.files ?? []));
          e.target.value = "";
        }}
      />
    </>
  );
}

export function AttachmentChips({ items, onRemove }: { items: ChatAttachment[]; onRemove?: (key: string) => void }) {
  if (!items.length) return null;
  return (
    <ul className="attach-chips">
      {items.map((a) => (
        <li key={a.key} className={`attach-chip is-${a.state} is-${a.kind}${a.reading ? " is-reading" : ""}${(a.reason || a.unchecked) && a.state === "ready" ? " is-needs" : ""}`}>
          {a.url ? <img src={a.url} alt="" /> : <Icon name={a.state === "failed" ? "info" : a.state === "ready" && !a.reading && !a.reason && !a.unchecked ? "checkCircle" : "document"} size={16} />}
          {a.unchecked && a.import_id ? (
            <a href={`#/add/review/${a.import_id}`} title={attachmentWords(a)}>
              {attachmentWords(a)}
            </a>
          ) : (
            <span title={attachmentWords(a)}>{attachmentWords(a)}</span>
          )}
          {onRemove ? <IconButton icon="close" size={14} label={`Remove ${a.name}`} onClick={() => onRemove(a.key)} /> : null}
        </li>
      ))}
    </ul>
  );
}

// ---------------------------------------------------------------- Today → Ask

let handoff: ChatAttachment[] = [];

/** Today hands its attachments to the Ask conversation it opens. */
export function setHandoff(items: ChatAttachment[]): void {
  handoff = items;
}

export function takeHandoff(): ChatAttachment[] {
  const h = handoff;
  handoff = [];
  return h;
}
