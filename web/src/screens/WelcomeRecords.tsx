// The import tools are only needed on the last step of setup.
import { useMemo, useState } from "react";
import { useApp } from "../app/state";
import { errorWords, toApiError } from "../lib/hooks";
import { Button, Notice } from "../components/ui";
import { firstName } from "../lib/format";
import { DropZone, ImportList, ImportNavContext, Review, SourceGuides, nextWaiting, type ImportNav } from "./AddRecord";

export default function RecordsStep({ finish, back }: { finish: () => Promise<void>; back: () => void }) {
  const { members } = useApp();
  const me = members.find((m) => m.relation?.toLowerCase() === "me") ?? members[0];
  const [error, setError] = useState("");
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
        Find your provider or see how to get a copy of your records.
      </p>
      <SourceGuides member={me} onConnected={() => setCount(c => c + 1)} onImported={n => setCount(c => c + n)} />
      <DropZone memberId={me?.id ?? null} onImported={(n) => setCount((c) => c + n)} />
      {/* Always: what was added earlier in setup (even before a restart) and still waits. */}
      <ImportList compact />
      {error && <Notice>{error}</Notice>}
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
            setError("");
            try {
              await finish();
            } catch (e) {
              setError(errorWords(toApiError(e)));
              setBusy(false);
            }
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
