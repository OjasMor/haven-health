// Hash routing: works the same in the native window, in a browser and behind the dev proxy,
// and needs no server fallback. Routes look like #/health/ldl?member=ID.

import { useEffect, useState } from "react";

export interface Route {
  path: string[]; // ["health", "ldl"]
  query: URLSearchParams;
}

export function parseHash(hash: string): Route {
  const raw = hash.replace(/^#/, "");
  const [p = "", q = ""] = raw.split("?");
  const path = p.split("/").filter(Boolean).map(decodeURIComponent);
  return { path, query: new URLSearchParams(q) };
}

export function href(path: string, query?: { [k: string]: string | null | undefined }): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(query ?? {})) if (v) qs.set(k, v);
  const s = qs.toString();
  return `#${path.startsWith("/") ? path : "/" + path}${s ? "?" + s : ""}`;
}

export function navigate(path: string, query?: { [k: string]: string | null | undefined }, replace = false): void {
  const next = href(path, query);
  if (replace) {
    window.history.replaceState(window.history.state, "", next);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  } else if (window.location.hash !== next) {
    window.location.hash = next;
  }
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parseHash(window.location.hash));
  useEffect(() => {
    const on = () => setRoute(parseHash(window.location.hash));
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}
