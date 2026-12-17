import { useEffect, useState } from "react";
import { api, type PortalAction, type PortalConnection, type PortalStatus } from "../api/client";
import type { Member } from "../api/types";
import { useApp } from "../app/state";
import { longDate, plural } from "../lib/format";
import { errorWords, toApiError, useResource } from "../lib/hooks";
import { href } from "../lib/router";
import { portalSignIn, supportsSource } from "../lib/shell";
import { matchesSource } from "../lib/guides";
import { SourceMark } from "./SourceMark";
import { Button, ErrorNote } from "./ui";
import "../styles/portals.css";

function brand(p: PortalConnection) {
  return p.host?.toLowerCase() === "fhir.kp.org" ? "kaiser" : "";
}

function Account({ portal: p, member, update, onConnected, openKaiser }: {
  openKaiser: () => void;
  onConnected?: () => void;
  portal: PortalConnection; member: Member; update: (response: PortalStatus) => void;
}) {
  const { dataChanged } = useApp();
  const [busy, setBusy] = useState<PortalAction>();
  const [automatic, setAutomatic] = useState(false);
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState(false);
  const [outage, setOutage] = useState(false);
  const [remove, setRemove] = useState(false);
  const unavailable = p.native_callback && !supportsSource("portalSignIn");
  async function act(action: PortalAction, tryBrowser = false) {
    if (busy) return;
    setBusy(action);
    setError("");
    try {
      const check = action === "start" && !tryBrowser && brand(p) === "kaiser";
      const next = await api.portalAction(member.id, p, action, action === "start" && automatic, check);
      setOutage(false);
      if (p.native_callback && action === "start") {
        const started = next.portals.find(item => item.id === p.id);
        if (started?.pending && !await portalSignIn(started.pending)) {
          await api.portalAction(member.id, started, "cancel").catch(() => undefined);
          update(await api.portals(member.id));
          setError("Haven couldn’t open secure sign-in. Check the app version and try again.");
          return;
        }
      }
      if (p.native_callback && action === "cancel" && p.pending) await portalSignIn(p.pending, true);
      update(next);
      if (action === "confirm" || action === "sync") dataChanged();
      if (action === "confirm") onConnected?.();
      setRemove(false);
      setAutomatic(false);
    } catch (e) {
      const reason = toApiError(e);
      setOutage(reason.code === "portal_unavailable");
      setError(errorWords(reason));
    } finally {
      setBusy(undefined);
    }
  }
  const action = (key: PortalAction, label: string, primary = false) =>
    <Button variant={primary ? "primary" : "quiet"} size="sm" disabled={!!busy || (key === "start" && p.device_registration && !automatic)} busy={busy === key}
      onClick={() => act(key)}>{label}</Button>;
  if (brand(p) === "kaiser" && !expanded && !p.connected && !p.pending && !unavailable && !p.error) {
    return <div className="portal portal-preview">
      <SourceMark id={brand(p)} icon="portal" />
      <div><strong>{p.name}</strong><p className="soft small">Connect for lab results</p></div>
      <Button size="sm" variant="primary" onClick={() => setExpanded(true)} aria-expanded={false}>Connect</Button>
    </div>;
  }
  return <div className="portal">
    <div className="portal-title"><SourceMark id={brand(p)} icon="portal" /><strong>{p.name}</strong>
      <span className="small soft">{p.host}</span></div>
    {p.pending ? <>
      {p.identity ? <>
        <p>Is this the same person? Check both names before importing.</p>
        <div className="patient-match">
          <div><span className="small soft">Portal patient</span><strong>{p.identity.name}</strong>{p.identity.birth ? longDate(p.identity.birth) : "Birth date unavailable"}</div>
          <div><span className="small soft">Haven profile</span><strong>{member.name}</strong>{member.birth_date ? longDate(member.birth_date) : "No birth date saved"}</div>
        </div>
        <p>{p.can_refresh ? "Haven will check for new final lab results every six hours." : "One-time import only. Sign in again for future results."}</p>
      </> : !p.error && <>
        <p role="status">Finish signing in with your provider, then return here.</p>
        {brand(p) === "kaiser" && <p className="soft small">If Kaiser shows an error before sign-in, cancel here and open the Kaiser Permanente download guide below.</p>}
      </>}
      <div className="portal-actions">
        {p.identity && action("confirm", "Same person, import labs", true)}
        {action("cancel", p.error ? "Dismiss" : "Cancel")}
      </div>
    </> : p.connected ? <>
      {p.last && <p role="status">Checked {new Date(p.last).toLocaleString()} · {plural(p.added ?? 0, "new result")}
        {!!p.skipped && " · " + p.skipped + " skipped"} {!onConnected && <a className="trend-link" href={href("/health", { member: member.id, kind: "changes" })}>Review changes</a>}</p>}
      {p.warning && <p className="reading-caution">Your provider returned a warning. Check the portal for any missing results.</p>}
      <p className="small soft">{p.automatic ? "Checks every six hours while Haven is running and this profile is unlocked." :
        "Automatic checks are off. Remove this connection to sign in again."} Verify missing or corrected results in your portal.</p>
      {remove && <p>Remove access from this Mac? Imported results stay in Haven. You can also revoke access in your portal.</p>}
      <div className="portal-actions">
        {remove ? <>{action("disconnect", "Remove access", true)}
          <Button variant="quiet" size="sm" onClick={() => setRemove(false)}>Cancel</Button></> : <>
          {p.automatic && (p.busy ? <span role="status">Checking…</span> : action("sync", "Check now", true))}
          <Button size="sm" disabled={!!busy} onClick={() => setRemove(true)}>{p.automatic ? "Disconnect" : "Remove connection"}</Button>
        </>}
      </div>
    </> : unavailable ? (
      <p>Secure sign-in needs a signed Haven build with provider access on macOS 14.4 or later. You can still add a downloaded report.</p>
    ) : <>
      <p>Sign in with your provider to add final lab results for {member.name}. Check the website address before signing in.</p>
      {p.device_registration && <p className="small soft">This provider requires ongoing access. A private key stays in your encrypted vault. For a one-time import, use the download guide.</p>}
      {p.offline && <label><input type="checkbox" checked={automatic} onChange={e => setAutomatic(e.target.checked)} />
        Check every six hours while Haven is running and this profile is unlocked, if the portal allows it</label>}
      <div className="portal-actions">
        {action("start", outage ? "Retry sign-in" : "Sign in with provider", !outage)}
        {brand(p) === "kaiser" && <Button size="sm" variant={outage ? "primary" : "quiet"}
          disabled={!!busy} onClick={openKaiser}>Import Kaiser ZIP</Button>}
      </div>
    </>}
    {!p.pending && !p.connected && !unavailable && <p className="small soft">Read-only access to patient details and observations. Only final lab results are added.</p>}
    {(error || p.error) && <ErrorNote message={error || p.error || ""} />}
    {outage && !p.pending && !p.connected && automatic &&
      <button type="button" disabled={!!busy} className="trend-link" onClick={() => act("start", true)}>Try directly in the browser</button>}
  </div>;
}

export function Portals({ member, query, onConnected, openKaiser }: {
  member: Member; query: string; onConnected?: () => void; openKaiser: () => void;
}) {
  const { data, reload, set, error } = useResource(s => api.portals(member.id, s), [member.id]);
  const polling = data?.portals.some(p => p.pending || p.busy);
  const automatic = data?.portals.some(p => p.connected && p.automatic);
  useEffect(() => {
    if (!polling && !automatic) return;
    // Only read the local connection status. The server schedules provider requests.
    const refresh = () => { if (!document.hidden) reload(); };
    const timer = window.setInterval(refresh, polling ? 1500 : 30_000);
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [polling, automatic, reload]);
  if (error) return <ErrorNote message={errorWords(error)} onRetry={reload} />;
  if (data?.invalid) return <ErrorNote message="Check the provider settings on this Mac and reopen Haven." />;
  if (!data?.portals.length) return null;
  const active = data.portals.filter(p => p.connected || p.pending);
  const options = data.portals.filter(p => !p.connected && !p.pending);
  const matching = options.filter(p => matchesSource(query, brand(p), p.name, p.host ?? ""));
  if (!active.length && !matching.length) return null;
  return <section className="portals" aria-label="Provider connections">
    {matching.length > 3 && <p className="soft small">Showing 3 of {matching.length} providers. Search to narrow the list.</p>}
    {[...active, ...matching.slice(0, 3)].map(p => <Account key={member.id + ":" + p.id}
      portal={p} member={member} update={set} onConnected={onConnected} openKaiser={openKaiser} />)}
  </section>;
}
