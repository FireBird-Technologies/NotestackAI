import posthog, { type CaptureResult } from "posthog-js";
import type { User } from "@notestack/shared/auth";

/**
 * Product analytics through PostHog: every page view, click and session replay of a visitor, and once they sign in,
 * all of it on their user id (the API records its own events on the same id, see backend observability/analytics.py).
 * A visitor's activity before signing up joins their account when they identify.
 *
 * Off unless VITE_POSTHOG_KEY is set at build time, and off in development unless VITE_POSTHOG_DEV=on, so local work
 * never lands in the real numbers. Events carry ids, kinds and counts only: never what a writer wrote, read or named.
 * Replays mask every input and the chat's text.
 */

const KEY: string = import.meta.env.VITE_POSTHOG_KEY ?? "";
const HOST: string = import.meta.env.VITE_POSTHOG_HOST || "https://us.i.posthog.com";
const ON = Boolean(KEY) && (!import.meta.env.DEV || import.meta.env.VITE_POSTHOG_DEV === "on");

/** What the writer did in the app that the API never hears about (the API records everything it does itself). */
type Events = {
  // Account
  sign_up: { method: string };
  login: { method: string };
  auth_started: { method: string; mode?: string }; // a sign in or sign up button pressed
  signup_code_sent: undefined;
  password_reset_started: undefined;
  // Onboarding (landing page clicks come from autocapture)
  onboarding_step_view: { step: string };
  onboarding_source_chosen: { kind: string; count?: number };
  onboarding_complete: { notebook_id?: string; source_count?: number };
  onboarding_skip: { step: string };
  // Notebook
  notebook_tab_switch: { tab: string };
  studio_option_open: { artifact_type: string; entry?: string };
  chat_answer_received: { ms: number; is_new_chat: boolean };
  chat_error: { message_kind: string };
  // Sharing, exporting
  share_dialog_open: { artifact_type?: string };
  artifact_download: { format: string; artifact_type?: string };
  copy_to_clipboard: { what: string };
  // Upgrade
  paywall_view: { trigger: string };
  plan_selected: { plan: string; cycle?: string };
  checkout_returned: { status: string };
};

let started = false;

/** Text without secrets: a shared link's token (/r/<token>, 22 url-safe characters, from share.py's
 * token_urlsafe(16); a subreddit name is at most 21) and the sign in ticket in /auth/callback's fragment. */
export function safeUrl(text: string): string {
  return text
    .replace(/\/r\/[A-Za-z0-9_-]{22}(?![A-Za-z0-9_-])/g, "/r/:token")
    .replace(/(\/auth\/callback[^#\s"']*)#[^\s"']*/g, "$1");
}

/** Every string in an event (URLs, previous page paths, autocaptured link hrefs, element chains), made safe. */
function scrub(value: unknown, depth = 0): unknown {
  if (typeof value === "string") return safeUrl(value);
  if (depth > 6 || !value || typeof value !== "object") return value;
  if (Array.isArray(value)) return value.map((v) => scrub(v, depth + 1));
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(value)) out[k] = scrub(v, depth + 1);
  return out;
}

function redact(event: CaptureResult | null): CaptureResult | null {
  if (!event) return event;
  event.properties = scrub(event.properties) as CaptureResult["properties"];
  if (event.$set) event.$set = scrub(event.$set) as CaptureResult["$set"];
  if (event.$set_once) event.$set_once = scrub(event.$set_once) as CaptureResult["$set_once"];
  return event;
}

export function initAnalytics(): void {
  if (!ON || started) return;
  started = true;
  posthog.init(KEY, {
    api_host: HOST,
    person_profiles: "identified_only", // anonymous visitors still count; a profile is made when they sign in
    capture_pageview: false, // RouteTracker sends one per route change, with the route's pattern
    capture_pageleave: true,
    autocapture: true, // every click, form submit and change
    rageclick: true,
    capture_dead_clicks: true,
    session_recording: {
      maskAllInputs: true,
      // The chat's questions and answers, chat titles, and anything marked ph-mask are the writer's own words.
      maskTextSelector: ".turn, .nbv-chat-link, .ph-mask",
    },
    persistence: "localStorage+cookie",
    before_send: redact,
  });
  posthog.register({ platform: "web" });
}

export function analyticsOn(): boolean {
  return started;
}

export function track<E extends keyof Events>(event: E, ...props: Events[E] extends undefined ? [] : [Events[E]]): void {
  if (!started) return;
  try {
    posthog.capture(event, props[0] as Record<string, unknown> | undefined);
  } catch {
    /* analytics never gets in the way */
  }
}

/** A page view: `route` is the matched pattern (/app/notebooks/:id), so paths group across notebooks. */
export function pageview(route: string, params: Record<string, string | undefined>): void {
  if (!started) return;
  try {
    posthog.capture("$pageview", { route, ...params });
  } catch {
    /* ignore */
  }
}

/** The signed-in user: everything from here on, and this visitor's history so far, is theirs. */
export function identify(user: User): void {
  if (!started) return;
  try {
    if (posthog.get_distinct_id() === user.id) return;
    posthog.identify(user.id, {
      email: user.is_guest ? undefined : user.email,
      name: user.name ?? undefined,
      auth_provider: user.auth_provider,
      is_guest: Boolean(user.is_guest),
    });
  } catch {
    /* ignore */
  }
}

/** Signed out: the next person on this browser starts as a new visitor. */
export function resetAnalytics(): void {
  if (!started) return;
  try {
    posthog.reset();
  } catch {
    /* ignore */
  }
}

/** Sent with every API request, so the server's events sit in the same session as the clicks and the replay. */
export function analyticsHeaders(): Record<string, string> {
  if (!started) return {};
  try {
    const id = posthog.get_session_id();
    return id ? { "X-POSTHOG-SESSION-ID": id } : {};
  } catch {
    return {};
  }
}
