// First launch: the promise, the agreement, the family, getting Haven ready, first records.
// Each step can be returned to; the download keeps going while the family is added.

import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { Member, Status } from "../api/types";
import { installed, recommendedModels, useApp } from "../app/state";
import { Avatar } from "../components/Avatar";
import { LabExample } from "../components/LabExample";
import { Icon } from "../components/Icon";
import { Button, Notice, Progress } from "../components/ui";
import { ageLabel, relationLabel } from "../lib/format";
import { errorWords, toApiError } from "../lib/hooks";
import { closeSample, openSample, supportsSource } from "../lib/shell";
import { MemberForm } from "./Family";
import { RestoreBackup } from "./Settings";

const RecordsStep = lazy(() => import("./WelcomeRecords"));

type Step = "promise" | "agreement" | "family" | "ready" | "records";
const STEPS: Step[] = ["promise", "agreement", "family", "ready", "records"];
const STEP_NAMES: { [K in Step]: string } = {
  promise: "Welcome",
  agreement: "Agreement",
  family: "Your family",
  ready: "Getting ready",
  records: "First records",
};

function Steps({ step, ready }: { step: Step; ready: boolean }) {
  const steps = ready ? STEPS.filter(s => s !== "ready") : STEPS;
  const i = steps.indexOf(step);
  return (
    <ol className="welcome-steps" aria-label={`Step ${i + 1} of ${steps.length}: ${STEP_NAMES[step]}`}>
      {steps.map((s, j) => (
        <li key={s} className={j === i ? "on" : j < i ? "done" : ""} aria-hidden="true" />
      ))}
    </ol>
  );
}

function Introduction({ next }: { next: () => void }) {
  const { status: { vault } } = useApp();
  return (
    <div className="welcome-intro">
      <div>
        <span className="welcome-mark" aria-hidden="true">
          haven<span className="wordmark-dot">.</span>
        </span>
        <h1>Care begins<br />at home.</h1>
        <p className="welcome-lede">
          Keep your family’s records in one place. See what changed in your labs, ask questions and plan your next visit.
        </p>
        <ul className="welcome-promises">
          <li>
            <Icon name="lock" />
            <div>
              <strong>{vault.encrypted ? "Private by default" : "Unencrypted development vault"}</strong>
              <span>{!vault.encrypted ? "Use fictional data only. Your files and records are stored in plain text."
                : vault.key_store === "file" ? "The key is stored beside this vault. Keep the whole folder private."
                : "Encrypted on your Mac. No account or cloud required."}</span>
            </div>
          </li>
          <li>
            <Icon name="ask" />
            <div>
              <strong>Check the source</strong>
              <span>Open the original report from a result or answer.</span>
            </div>
          </li>
        </ul>
        <div className="intro-actions">
          <Button variant="primary" size="lg" onClick={next} data-autofocus>
            Get started <Icon name="arrowRight" />
          </Button>
          {supportsSource("openSample") && <Button onClick={openSample}>Explore a sample family</Button>}
          <RestoreBackup label="Restore from a backup" variant="quiet" />
        </div>
        <p className="intro-free">Free and open source. No ads or subscriptions.</p>
      </div>
      <LabExample />
    </div>
  );
}

function Agreement({ next, back }: { next: () => void; back?: () => void }) {
  const { refreshStatus, status } = useApp();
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
      <h1>{status.sample ? "Meet the Rivera family" : "Before we begin"}</h1>
      <p className="welcome-lede">{status.sample
        ? "These records are fictional. Keep personal details out of this window. Changes disappear when the tour ends."
        : "How Haven uses your records and when to seek medical care."}</p>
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
            Haven is not a doctor and not a medical device. It cannot examine anyone, it does not diagnose, and it does not replace care from a professional who knows you. Ask your doctor or pharmacist before changing a prescribed medicine.
          </p>
        </section>
        <section>
          <h2>It can be wrong</h2>
          <p>
            Haven reads documents and writes answers with software that can make mistakes, including about numbers. Use the source links to check personal results against the originals. If something does not look right, trust your doctor and your own judgement.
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
            Your vault and answers stay on this Mac. You can transfer selected readings, scanned pages or a visit report between Haven and your iPhone over your local network. You control downloads, provider connections, backups and exports. Saved reports and files you share are outside the vault.
          </p>
        </section>
      </div>
      <label className="check">
        <input type="checkbox" checked={ok} onChange={(e) => setOk(e.target.checked)} />
        <span>I understand that Haven gives health information, not medical advice, and that I should call for help in an emergency.</span>
      </label>
      {error ? <Notice>{error}</Notice> : null}
      <div className="welcome-actions">
        {back && <Button variant="quiet" onClick={back}>
          {status.sample ? "Close sample" : "Back"}
        </Button>}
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

function ReadyStep({ back }: { back: () => void }) {
  const { download, models, modelCheck, refreshModels } = useApp();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const missing = recommendedModels(models).filter(m => !installed(m));
  const running = download?.state === "downloading";
  const checked = modelCheck === "ready" && download;
  // Also pick up completion if the local event stream was interrupted.
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(refreshModels, 5000);
    return () => clearInterval(timer);
  }, [running, refreshModels]);

  const handleDownload = async () => {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      if (checked) {
        for (const m of missing) {
          if (running && m.state === "downloading") await api.cancelModel(m.id);
          if (!running && (m.state === "missing" || m.state === "error")) await api.downloadModel(m.id);
        }
      }
    } catch (e) {
      setError(errorWords(toApiError(e)));
    } finally {
      await refreshModels();
      setBusy(false);
    }
  };

  if (modelCheck === "pending") return <p role="status">Checking this Mac for models…</p>;
  const retry = !checked || download.state === "error";
  return (
    <div className="welcome-ready">
      <h1>{checked ? "Set up local answers" : "Check installed models"}</h1>
      {checked ? <>
        <p className="welcome-lede">Haven uses these models on your Mac to read records and answer questions privately.</p>
        <ul className="ready-card" aria-label="Models to download">
          {missing.map(m => (
            <li key={m.id}>
              <div>
                <strong>{m.name.split(" (")[0]}</strong>
                <span className="soft small">{m.role === "doctor" ? "Answers questions and reads reports" : m.label}</span>
              </div>
              <span className="num soft">{m.state === "downloading" ? Math.floor(m.progress * 100) + "%" :
                m.size_gb < 0.1 ? "Under 100 MB" : m.size_gb < 1 ? Math.round(m.size_gb * 1000) + " MB" : m.size_gb.toFixed(1) + " GB"}</span>
            </li>
          ))}
        </ul>
        {(running || download.state === "paused") && <Progress value={download.progress} label="Download progress" />}
        {download.state === "error" && <Notice>{download.message || "The download stopped. Check your connection and try again."}</Notice>}
      </> : <Notice>Haven couldn’t check the models on this Mac. Try again to continue.</Notice>}
      {error && <Notice>{error}</Notice>}
      <div className="welcome-actions">
        <Button variant="quiet" onClick={back}>Back</Button>
        <Button variant="primary" size="lg" busy={busy} onClick={handleDownload}
          icon={running ? "pause" : download?.state === "paused" ? "play" : "download"}>
          {retry ? "Try again" : running ? "Pause" : download.state === "paused" ? "Resume" : "Download"}
        </Button>
      </div>
    </div>
  );
}

export function Welcome({ onDone }: { onDone: (s: Status) => void }) {
  const { status, membersLoaded, members, modelCheck, download, refreshModels } = useApp();
  const ready = modelCheck === "ready" && download?.state === "done";
  const [requested, setStep] = useState<Step>(status.consent_accepted ? "family" : "promise");
  const step = requested === "ready" && ready ? "records" : requested;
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
    } catch (error) {
      await refreshModels();
      throw error;
    }
  };

  if (status.sample) {
    return <div className="welcome">
      <div className="welcome-top" aria-hidden="true" />
      <div className="welcome-inner">
        <div className="welcome-step">
          <Agreement next={() => onDone({ ...status, consent_accepted: true, onboarding_done: true })}
            back={supportsSource("closeSample") ? closeSample : undefined} />
        </div>
      </div>
    </div>;
  }

  return (
    <div className="welcome">
      <div className="welcome-top" aria-hidden="true" />
      <div className={`welcome-inner welcome-${step}`}>
        {step !== "promise" ? <Steps step={step} ready={ready} /> : null}
        <div className="welcome-step" key={step}>
          {step === "promise" ? <Introduction next={() => go("agreement")} /> : null}
          {step === "agreement" ? <Agreement next={() => go("family")} back={() => go("promise")} /> : null}
          {step === "family" ? <FamilyStep next={() => go("ready")} back={() => go("agreement")} /> : null}
          {step === "ready" ? <ReadyStep back={() => go("family")} /> : null}
          {step === "records" && (
            <Suspense fallback={<div role="status" className="screen-loading">Opening import tools…</div>}>
              <RecordsStep finish={finish} back={() => go("family")} />
            </Suspense>
          )}
        </div>
      </div>
    </div>
  );
}
