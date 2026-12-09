// First launch: the promise, the agreement, the family, getting Haven ready, first records.
// Each step can be returned to; the download keeps going while the family is added.

import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import type { Member, Status } from "../api/types";
import { useApp } from "../app/state";
import { Avatar } from "../components/Avatar";
import { Icon } from "../components/Icon";
import { Button, Notice, Progress } from "../components/ui";
import { ageLabel, durationLabel, firstName, relationLabel } from "../lib/format";
import { errorWords, toApiError } from "../lib/hooks";
import { MemberForm } from "./Family";
import { DropZone, ImportList, ImportNavContext, Review, SourceGuides, nextWaiting, type ImportNav } from "./AddRecord";
import { RestoreBackup } from "./Settings";

type Step = "promise" | "agreement" | "family" | "ready" | "records";
const STEPS: Step[] = ["promise", "agreement", "family", "ready", "records"];
const STEP_NAMES: { [K in Step]: string } = {
  promise: "Welcome",
  agreement: "Agreement",
  family: "Your family",
  ready: "Getting ready",
  records: "First records",
};

function Steps({ step }: { step: Step }) {
  const i = STEPS.indexOf(step);
  return (
    <ol className="welcome-steps" aria-label={`Step ${i + 1} of ${STEPS.length}: ${STEP_NAMES[step]}`}>
      {STEPS.map((s, j) => (
        <li key={s} className={j === i ? "on" : j < i ? "done" : ""} aria-hidden="true" />
      ))}
    </ol>
  );
}

/** A household, drawn as the avatars Haven uses: four people, close together. */
function Household() {
  return (
    <svg className="household" viewBox="0 0 320 300" aria-hidden="true">
      <circle cx="118" cy="128" r="74" fill="var(--avatar-clay)" />
      <circle cx="212" cy="112" r="62" fill="var(--avatar-forest)" />
      <circle cx="196" cy="214" r="44" fill="var(--avatar-sage)" />
      <circle cx="96" cy="232" r="36" fill="var(--avatar-oat-deep)" />
      <path d="M150 196c0-22 14-40 40-46-2 26-18 42-40 46zm0 0l14-16" fill="none" stroke="var(--forest)" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Promise_({ next }: { next: () => void }) {
  return (
    <div className="welcome-promise">
      <Household />
      <span className="welcome-mark" aria-hidden="true">
        haven<span className="wordmark-dot">.</span>
      </span>
      <h1>Care begins at home.</h1>
      <p className="welcome-lede">
        A private place for your family's health. Keep everyone's records together, understand them in plain words, and get ready for doctor visits.
      </p>
      <ul className="welcome-promises">
        <li>
          <Icon name="lock" size={20} />
          <div>
            <strong>Stays on this Mac</strong>
            <span>No account, no cloud. Your records never leave this computer.</span>
          </div>
        </li>
        <li>
          <Icon name="family" size={20} />
          <div>
            <strong>For everyone you love</strong>
            <span>A profile for each person, from newborns to grandparents.</span>
          </div>
        </li>
        <li>
          <Icon name="leaf" size={20} />
          <div>
            <strong>Free, for good</strong>
            <span>Open source, with no ads and no subscription.</span>
          </div>
        </li>
      </ul>
      <Button variant="primary" size="lg" onClick={next} data-autofocus>
        Get started
      </Button>
      <p className="welcome-restore soft small">
        Moving from another Mac? <RestoreBackup label="Restore from a backup" variant="quiet" />
      </p>
    </div>
  );
}

function Agreement({ next, back }: { next: () => void; back: () => void }) {
  const { refreshStatus } = useApp();
  const [ok, setOk] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const accept = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.consent(true);
      await refreshStatus(); // opens the consent gate: the family and models load now
      next();
    } catch (e) {
      setError(errorWords(toApiError(e)));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="welcome-agreement">
      <h1>Before we begin</h1>
      <p className="welcome-lede">Please read this. It is short, and it matters.</p>
      <div className="agreement" tabIndex={0} aria-label="The agreement">
        <section>
          <h2>What Haven is</h2>
          <p>
            Haven keeps your family's health records on this Mac and helps you understand them. It can explain results, show how things change over time, suggest what might be going on, and help you prepare questions for your doctor.
          </p>
        </section>
        <section>
          <h2>What Haven is not</h2>
          <p>
            Haven is not a doctor and not a medical device. It cannot examine anyone, it does not diagnose, and it does not replace care from a professional who knows you. Do not start, stop or change a prescribed medicine because of something Haven says; ask your doctor or pharmacist first.
          </p>
        </section>
        <section>
          <h2>It can be wrong</h2>
          <p>
            Haven reads documents and writes answers with software that can make mistakes, including about numbers. Every answer shows the records it used, so you can check. If something does not look right, trust your doctor and your own judgement.
          </p>
        </section>
        <section className="agreement-emergency">
          <h2>In an emergency</h2>
          <p>
            If someone may be seriously ill or hurt, call your local emergency number (911 in the US) or go to the nearest emergency room. Do not wait for Haven. If you are thinking about harming yourself, call or text 988 in the US.
          </p>
        </section>
        <section>
          <h2>Your privacy</h2>
          <p>
            Everything you add stays on this Mac, in Haven's own folder. Haven has no account and sends nothing about you anywhere. The only time it uses the internet is to download what it needs to work, when you ask it to. You can back up, move or erase everything from Settings.
          </p>
        </section>
      </div>
      <label className="check">
        <input type="checkbox" checked={ok} onChange={(e) => setOk(e.target.checked)} />
        <span>I understand that Haven gives health information, not medical advice, and that I should call for help in an emergency.</span>
      </label>
      {error ? <Notice>{error}</Notice> : null}
      <div className="welcome-actions">
        <Button variant="quiet" onClick={back}>
          Back
        </Button>
        <Button variant="primary" size="lg" disabled={!ok} busy={busy} onClick={accept}>
          Agree and continue
        </Button>
      </div>
    </div>
  );
}

function FamilyStep({ next, back }: { next: () => void; back: () => void }) {
  const { members, membersLoaded, refreshMembers } = useApp();
  const [adding, setAdding] = useState(members.length > 0 ? false : true);
  // The family loads after the agreement: with people already there (a seeded or restored
  // Haven), close the empty form so Continue works without a Cancel first (QA).
  const settled = useRef(false);
  useEffect(() => {
    if (settled.current || !membersLoaded) return;
    if (members.length > 0) {
      settled.current = true;
      setAdding(false);
    }
  }, [membersLoaded, members.length]);
  const hasMe = members.some((m) => m.relation?.toLowerCase() === "me");
  return (
    <div className="welcome-family">
      <h1>{members.length === 0 ? "Let's start with you" : "Who else do you care for?"}</h1>
      <p className="welcome-lede">
        {members.length === 0
          ? "Just a name is enough. A birthday helps Haven give answers that fit your age."
          : "Add a partner, children, parents, anyone whose health you help look after. You can add more later."}
      </p>
      {members.length ? (
        <ul className="welcome-people">
          {members.map((m: Member) => (
            <li key={m.id}>
              <Avatar member={m} size={44} />
              <span>
                <strong>{m.name}</strong>
                <span className="soft small">{[relationLabel(m.relation), ageLabel(m.birth_date)].filter(Boolean).join(", ")}</span>
              </span>
              <Icon name="check" size={18} className="welcome-people-check" />
            </li>
          ))}
        </ul>
      ) : null}
      {adding ? (
        <div className="welcome-form">
          <MemberForm
            first={!hasMe}
            onSaved={async () => {
              await refreshMembers();
              setAdding(false);
            }}
            onCancel={members.length ? () => setAdding(false) : undefined}
            submitLabel={hasMe ? "Add to your family" : "Continue"}
          />
        </div>
      ) : (
        <Button icon="plus" onClick={() => setAdding(true)}>
          Add someone
        </Button>
      )}
      <div className="welcome-actions">
        <Button variant="quiet" onClick={back}>
          Back
        </Button>
        {/* While the form is open its own button is the one to press: never two "Continue"s. */}
        {!adding ? (
          <Button variant="primary" size="lg" disabled={members.length === 0} onClick={next}>
            {members.length > 1 ? "Continue" : "Continue with just me"}
          </Button>
        ) : null}
      </div>
    </div>
  );
}

function ReadyStep({ next, back }: { next: () => void; back: () => void }) {
  const { download, models, refreshModels } = useApp();
  const [error, setError] = useState<string | null>(null);
  const [rate, setRate] = useState<number | null>(null); // GB per second, measured here
  const lastRef = useRef<{ t: number; gb: number } | null>(null);

  useEffect(() => {
    if (!download || download.state !== "downloading") {
      lastRef.current = null;
      return;
    }
    const nowT = performance.now();
    const last = lastRef.current;
    if (last && nowT - last.t > 900) {
      const r = (download.doneGb - last.gb) / ((nowT - last.t) / 1000);
      if (r > 0) setRate((prev) => (prev ? prev * 0.7 + r * 0.3 : r));
      lastRef.current = { t: nowT, gb: download.doneGb };
    } else if (!last) lastRef.current = { t: nowT, gb: download.doneGb };
  }, [download]);

  const start = async () => {
    setError(null);
    try {
      for (const id of download?.ids ?? []) {
        const m = models.find((x) => x.id === id);
        if (m && (m.state === "missing" || m.state === "error")) await api.downloadModel(id);
      }
      await refreshModels();
    } catch (e) {
      setError(errorWords(toApiError(e)));
    }
  };
  const pause = async () => {
    for (const id of download?.ids ?? []) {
      const m = models.find((x) => x.id === id);
      if (m?.state === "downloading") await api.cancelModel(id).catch(() => {});
    }
    await refreshModels();
  };

  const d = download;
  const pct = Math.round((d?.progress ?? 0) * 100);
  const leftGb = d ? Math.max(0, d.totalGb - d.doneGb) : 0;
  // Runtime messages read like "12.3 of 51.7 GB · about 13 minutes left"; the card already
  // shows the totals, so keep only the time.
  const fromServer = /about (.+? left)/i.exec(d?.message ?? "")?.[1];
  const eta = fromServer ? `About ${fromServer}` : rate ? durationLabel(leftGb / rate) + " left" : null;

  return (
    <div className="welcome-ready">
      <h1>{d?.state === "done" ? "Haven is ready" : "Getting Haven ready"}</h1>
      <p className="welcome-lede">
        To understand records and answer questions without the internet, Haven keeps everything it needs on this Mac. That means one large download, once.
      </p>
      {!d ? (
        <Notice>Haven could not check what it needs to download. You can continue and try again from Settings.</Notice>
      ) : (
        <div className="ready-card">
          <div className="ready-numbers">
            <span className="ready-pct num">{d.state === "done" ? "Done" : `${pct}%`}</span>
            <span className="soft">
              {d.state === "done"
                ? `${d.totalGb.toFixed(1)} GB, all on this Mac`
                : `${d.doneGb.toFixed(1)} of ${d.totalGb.toFixed(1)} GB`}
            </span>
          </div>
          <Progress value={d.progress} label="Download progress" />
          <div className="ready-foot">
            <span className="soft">
              {d.state === "downloading"
                ? eta ?? "Working out how long this will take…"
                : d.state === "paused"
                  ? "Paused. It will pick up where it left off."
                  : d.state === "error"
                    ? d.message ?? "The download stopped. Check the internet connection and try again."
                    : d.state === "done"
                      ? "You will not need to do this again."
                      : `${d.totalGb.toFixed(1)} GB. ${durationLabel((d.totalGb * 1e9) / 12.5e6)} on a fast home connection (100 megabits a second); longer on a slower one.`}
            </span>
            {d.state === "downloading" ? (
              <Button size="sm" variant="quiet" icon="pause" onClick={pause}>
                Pause
              </Button>
            ) : d.state === "paused" || d.state === "missing" || d.state === "error" ? (
              <Button size="sm" variant={d.state === "missing" ? "primary" : "secondary"} icon={d.state === "missing" ? "download" : "play"} onClick={start}>
                {d.state === "missing" ? "Start download" : d.state === "error" ? "Try again" : "Resume"}
              </Button>
            ) : null}
          </div>
        </div>
      )}
      {error ? <Notice>{error}</Notice> : null}
      {d && d.state !== "done" ? (
        <p className="ready-meanwhile">
          <Icon name="checkCircle" size={16} />
          You can carry on and add records while this downloads. Answers, explanations and visit briefs start working when it finishes.
        </p>
      ) : null}
      <div className="welcome-actions">
        <Button variant="quiet" onClick={back}>
          Back
        </Button>
        <Button variant="primary" size="lg" onClick={next}>
          Continue
        </Button>
      </div>
    </div>
  );
}

function RecordsStep({ finish, back }: { finish: () => Promise<void>; back: () => void }) {
  const { members } = useApp();
  const me = members.find((m) => m.relation?.toLowerCase() === "me") ?? members[0];
  const [busy, setBusy] = useState(false);
  const [count, setCount] = useState(0);
  // The router is not mounted during setup: the review opens here, and finishing it comes
  // back to this step (owner P1: "Check them" did nothing).
  const [reviewing, setReviewing] = useState<string | null>(null);
  const closeReview = () => {
    setReviewing(null);
    document.querySelector(".welcome")?.scrollTo({ top: 0 });
  };
  const nav = useMemo<ImportNav>(
    () => ({
      openReview: (id) => {
        setReviewing(id);
        document.querySelector(".welcome")?.scrollTo({ top: 0 });
      },
      finishReview: async (id, batch) => {
        const next = await nextWaiting(id, batch);
        if (next) setReviewing(next.id);
        else closeReview();
      },
      exitReview: closeReview,
      addPerson: null,
      backHref: null,
    }),
    [],
  );
  if (reviewing)
    return (
      <ImportNavContext.Provider value={nav}>
        <div className="welcome-records welcome-review">
          <Button variant="quiet" size="sm" icon="chevronLeft" onClick={closeReview}>
            Back to adding records
          </Button>
          <Review key={reviewing} id={reviewing} />
        </div>
      </ImportNavContext.Provider>
    );
  return (
    <ImportNavContext.Provider value={nav}>
    <div className="welcome-records">
      <h1>Add your first records</h1>
      <p className="welcome-lede">
        Bring in what you already have: an Apple Health export, a download from your patient portal, a lab report or a photo of a prescription. Haven reads them and puts everything in order.
      </p>
      <DropZone memberId={me?.id ?? null} compact onImported={(n) => setCount((c) => c + n)} />
      {/* Always: what was added earlier in setup (even before a restart) and still waits. */}
      <ImportList compact />
      <SourceGuides />
      <div className="welcome-actions">
        <Button variant="quiet" onClick={back}>
          Back
        </Button>
        <Button
          variant="primary"
          size="lg"
          busy={busy}
          onClick={async () => {
            setBusy(true);
            await finish();
          }}
        >
          {count ? "Open Haven" : "Skip for now"}
        </Button>
      </div>
      {me ? <p className="soft small welcome-who">Records you add here go to {firstName(me.name)}. You can change whose they are later.</p> : null}
    </div>
    </ImportNavContext.Provider>
  );
}

export function Welcome({ onDone }: { onDone: (s: Status) => void }) {
  const { status, membersLoaded, members } = useApp();
  const [step, setStep] = useState<Step>(status.consent_accepted ? "family" : "promise");
  const go = (s: Step) => {
    setStep(s);
    document.querySelector(".welcome")?.scrollTo({ top: 0 });
  };

  // Coming back mid-way (agreement already accepted, people already added).
  useEffect(() => {
    if (membersLoaded && status.consent_accepted && members.length > 0 && step === "family") go("ready");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [membersLoaded]);

  const finish = async () => {
    try {
      const s = await api.onboarding(true);
      onDone(s);
    } catch {
      onDone({ ...status, consent_accepted: true, onboarding_done: true });
    }
  };

  return (
    <div className="welcome">
      <div className="welcome-top" aria-hidden="true" />
      <div className={`welcome-inner welcome-${step}`}>
        {step !== "promise" ? <Steps step={step} /> : null}
        <div className="welcome-step" key={step}>
          {step === "promise" ? <Promise_ next={() => go("agreement")} /> : null}
          {step === "agreement" ? <Agreement next={() => go("family")} back={() => go("promise")} /> : null}
          {step === "family" ? <FamilyStep next={() => go("ready")} back={() => go("agreement")} /> : null}
          {step === "ready" ? <ReadyStep next={() => go("records")} back={() => go("family")} /> : null}
          {step === "records" ? <RecordsStep finish={finish} back={() => go("ready")} /> : null}
        </div>
      </div>
    </div>
  );
}
