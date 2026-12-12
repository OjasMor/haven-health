// Haven's interface. First launch shows Welcome; after that, the frame and its screens.

import { useEffect, useState } from "react";
import { ApiError, api } from "./api/client";
import type { Status } from "./api/types";
import { Frame } from "./app/Frame";
import { AppProvider, useApp } from "./app/state";
import { Button } from "./components/ui";
import { useRoute } from "./lib/router";
import { usePrivacyVersion } from "./lib/privacy";
import { AddRecord } from "./screens/AddRecord";
import { Ask } from "./screens/Ask";
import { Family } from "./screens/Family";
import { Health } from "./screens/Health";
import { Medicines } from "./screens/Medicines";
import { Records } from "./screens/Records";
import { Sample } from "./screens/Sample";
import { SettingsScreen } from "./screens/Settings";
import { Today } from "./screens/Today";
import { Visits } from "./screens/Visits";
import { Welcome } from "./screens/Welcome";
import "./styles/app.css";
import "./styles/components.css";
import "./styles/screens.css";
import "./styles/labs.css";
import "./styles/history.css";
import "./styles/compact.css";

export const APP_NAME = "Haven";
export const WORDMARK = "haven.";
export const TAGLINE = "Care begins at home.";

type Boot = { kind: "loading" } | { kind: "ok"; status: Status } | { kind: "error"; message: string };

function Screens() {
  const route = useRoute();
  const { settings, dataVersion, status } = useApp();
  const requested = route.path[0];
  const section = status.sample && (!requested || requested === "add" || requested === "settings" || (requested === "ask" && !status.ready))
    ? "sample" : requested ?? "today";
  let screen;
  switch (section) {
    case "sample":
      screen = status.sample ? <Sample /> : <Today />;
      break;
    case "ask":
      screen = <Ask key={route.askSession ?? 0} route={route} />;
      break;
    case "family":
      screen = <Family route={route} />;
      break;
    case "records":
      screen = <Records route={route} />;
      break;
    case "health":
      screen = <Health route={route} />;
      break;
    case "medicines":
      screen = <Medicines route={route} />;
      break;
    case "visits":
      screen = <Visits route={route} />;
      break;
    case "add":
      screen = <AddRecord route={route} />;
      break;
    case "settings":
      screen = <SettingsScreen route={route} />;
      break;
    default:
      screen = <Today />;
  }
  return (
    <Frame section={section === "welcome" ? "today" : section}>
      <div className="screen" key={`${section}-${settings?.units ?? "us"}-${section === "ask" ? 0 : dataVersion}`}>
        {screen}
      </div>
    </Frame>
  );
}

function Gate() {
  const [boot, setBoot] = useState<Boot>({ kind: "loading" });
  const [tries, setTries] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    api
      .status(ctrl.signal)
      .then((status) => setBoot({ kind: "ok", status }))
      .catch((err: unknown) => {
        if (ctrl.signal.aborted) return;
        // The server may still be starting: try a few times quietly before saying so.
        if (tries < 4) {
          setTimeout(() => setTries((t) => t + 1), 800);
          return;
        }
        setBoot({ kind: "error", message: err instanceof ApiError ? err.message : "Haven is not answering." });
      });
    return () => ctrl.abort();
  }, [tries]);

  if (boot.kind === "loading") {
    return (
      <div className="boot">
        <span className="boot-mark">haven<span className="wordmark-dot">.</span></span>
      </div>
    );
  }
  if (boot.kind === "error") {
    return (
      <div className="boot boot-error">
        <span className="boot-mark">haven<span className="wordmark-dot">.</span></span>
        <p>{boot.message} If you just opened Haven, give it a moment.</p>
        <Button variant="primary" onClick={() => { setBoot({ kind: "loading" }); setTries(0); }}>
          Try again
        </Button>
      </div>
    );
  }
  const s = boot.status;
  return (
    <AppProvider initialStatus={s}>
      {!s.consent_accepted || !s.onboarding_done ? (
        <Welcome onDone={(status) => setBoot({ kind: "ok", status })} />
      ) : (
        <Screens />
      )}
    </AppProvider>
  );
}

export function App() {
  const privacyVersion = usePrivacyVersion();
  return <Gate key={privacyVersion} />;
}
