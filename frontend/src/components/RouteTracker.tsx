import { useEffect } from "react";
import { matchPath, useLocation } from "react-router-dom";
import { pageview } from "../lib/analytics";

/** The app's routes as patterns, most specific first: a page view names the pattern, so paths group across ids. */
const PATTERNS = [
  "/app/notebooks/:id",
  "/app/reports/:id",
  "/app/artifacts/:id",
  "/app/videos/new",
  "/app/videos/:id",
  "/app/launchpad/kits/:id",
  "/tools/:slug",
  "/blogs/:slug",
  "/r/:token",
];

/** Which id a pattern's :id is, for filtering a person's page views by notebook or artifact. */
const ID_NAMES: Record<string, string> = {
  "/app/notebooks/:id": "notebook_id",
  "/app/reports/:id": "artifact_id",
  "/app/artifacts/:id": "artifact_id",
  "/app/videos/:id": "artifact_id",
  "/app/launchpad/kits/:id": "kit_id",
};

let lastSent = ""; // the location last sent: StrictMode runs effects twice in development

/** One $pageview per route change (search and hash changes included: tabs and dialogs live there). */
export default function RouteTracker() {
  const { pathname, search, hash } = useLocation();
  useEffect(() => {
    const where = pathname + search + hash;
    if (where === lastSent) return;
    lastSent = where;
    const pattern = PATTERNS.find((p) => matchPath(p, pathname));
    const params: Record<string, string | undefined> = {};
    if (pattern) {
      const m = matchPath(pattern, pathname);
      const idName = ID_NAMES[pattern];
      if (idName && m?.params.id) params[idName] = m.params.id;
      if (m?.params.slug) params.slug = m.params.slug;
    }
    const tab = new URLSearchParams(search).get("tab");
    if (tab) params.tab = tab;
    if (hash && !pathname.startsWith("/auth")) params.section = hash.slice(1); // /auth/callback's hash is a ticket
    pageview(pattern ?? pathname, params); // the share token (/r/:token) is never sent: only the pattern
  }, [pathname, search, hash]);
  return null;
}
