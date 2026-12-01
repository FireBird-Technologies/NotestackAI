# Product analytics (PostHog)

Every visitor's page views, clicks and session replays (web), and every action a signed-in user takes through the
API (web, iOS/Android and the MCP apps), go to one PostHog project. Each person's id is their Notestack **user id**.

- Web: `frontend/src/lib/analytics.ts` (posthog-js), `frontend/src/components/RouteTracker.tsx` (page views).
- API: `backend/app/observability/analytics.py` (one event per signed-in request, through the middleware in
  `main.py`), `posthog_client.py` (the client), plus sign up / login / guest in `routers/auth.py`, plan changes in
  `services/billing.py`, and artifact or import outcomes in `services/jobs.py`.
- Off with no key: `POSTHOG_API_KEY` (backend/.env) and `VITE_POSTHOG_KEY` (Cloudflare Pages, at build time). Local
  `npm run dev` sends nothing unless `VITE_POSTHOG_DEV=on`.

Events carry ids, kinds, counts and timings, never what a writer wrote. Replays mask every input, the chat's
questions and answers, chat titles, and anything with the class `ph-mask`. Share tokens and sign in tickets are
removed from URLs before they are sent.

## Seeing one user's whole story

1. **People** → search by user id (or email) → open the person.
2. **Activity** tab: every event, newest first, with a date range picker. Pre-signup visits on the same browser are
   merged into the person when they sign in.
3. **Recordings** tab (or **Session replay** filtered by the person): one row per session with its start time and
   duration. Open one to watch it. The event list beside the player includes the API events of that session, because
   the app sends its PostHog session id with each request (`X-POSTHOG-SESSION-ID`).
4. Person properties: `email`, `auth_provider`, `is_guest`, `plan`, `signup_at`, `last_active_at`, and the first time
   they did each key thing: `first_notebook_at`, `first_source_at`, `first_chat_at`, `first_artifact_at`,
   `first_artifact_completed_at`, `first_video_at`, `first_share_at`, `first_paid_at`.

## Finding visitors who never chat or create anything

Set these up once in PostHog:

- **Funnel** (Product analytics → New insight → Funnels):
  `$pageview` (route `/`) → `user_signed_up` → `notebook_created` → `source_added` → `chat_message_sent` →
  `artifact_generated` → `artifact_completed`. Click any step's drop-off to see who stopped there, and open their
  recordings.
- **Cohorts** (People → Cohorts):
  - Signed up, never chatted: `signup_at` is set and `first_chat_at` is not set.
  - Signed up, never created an artifact: `signup_at` is set and `first_artifact_at` is not set.
  - Opened a studio option but never generated: did `studio_option_open` and did not do `artifact_generated` in the
    last 30 days.
  - Hit a plan limit: did `paywall_view` with `trigger` starting `limit:`.
- **Paths** insight starting at `onboarding_step_view` or `$pageview` `/app/start`: where new users go next.
- **Retention**: first event `user_signed_up`, returning event `chat_message_sent` or `artifact_generated`.

To count actions per user, use a Trends insight on the event with **Count per user** or a breakdown by person.

## Events

Every event has `source` (`web`, `mobile`, `mcp`), and the API's events also have `route`, `status_code`, `success`,
`duration_ms` and, when it failed, `error` (`plan_limit`, `not_found`, ...). Ids from the URL (`notebook_id`,
`artifact_id`, ...) are included.

**From the API (every signed-in action):**

| Area | Events |
|---|---|
| Account | `user_signed_up`, `user_logged_in`, `user_logged_out`, `account_deleted`, `guest_started`, `guest_resumed`, `guest_converted` |
| Notebooks | `notebook_created` (`from`: new / topic), `notebook_updated`, `notebook_deleted`, `notebook_archive_opened`, `notebook_posts_added`, `notebook_post_removed` |
| Sources | `source_added` (`kind`: feed / url / file / notebooklm), `source_synced`, `source_removed`, `post_deleted`, `import_completed`, `import_failed` |
| Chat | `chat_message_sent` (`is_new_chat`, `is_retry`, `asked_from`), `chat_answer_rated`, `chat_deleted` |
| Artifacts (all carry `artifact_type`: report, quiz, flashcards, mind_map, infographic, slide_deck, audio_overview, video, ...) | `artifact_generated` (`via: chat` when the chat started it), `artifact_completed`, `artifact_failed` (`duration_s`), `artifact_edited`, `artifact_rated`, `artifact_retried`, `artifact_deleted`, `slide_deck_edited`, `report_block_added`, `report_block_removed` |
| Sharing | `share_created`, `share_updated`, `share_removed` |
| Videos | `video_created`, `video_uploaded`, `video_edited`, `video_script_approved`, `video_deleted`, voice and style events |
| Billing | `checkout_started`, `checkout_confirmed`, `billing_portal_opened`, `subscription_started`, `subscription_changed`, `subscription_canceled` |
| Everything else | Launchpad, voice, memory, settings, support and connector events; any endpoint not named yet is `api_action` with its `route` |

**From the web app (what the API never sees):**

| Event | When |
|---|---|
| `$pageview` | every route change, with `route` as a pattern (`/app/notebooks/:id`) and `notebook_id` / `artifact_id` |
| `$autocapture`, `$rageclick`, `$dead_click`, `$pageleave` | every click, form submit and change; leaving a page |
| `auth_started`, `signup_code_sent`, `password_reset_started`, `sign_up`, `login` | the sign in and sign up form |
| `onboarding_step_view`, `onboarding_source_chosen`, `onboarding_complete`, `onboarding_skip` | `/welcome` |
| `studio_option_open` (`artifact_type`), `notebook_tab_switch` | a studio dialog or a side panel opened |
| `chat_answer_received` (`ms`), `chat_error` | the chat's answer arrived, or failed |
| `share_dialog_open`, `copy_to_clipboard`, `artifact_download` (`format`) | sharing and downloads |
| `paywall_view` (`trigger`), `plan_selected`, `checkout_returned` | the upgrade popup and checkout |

**iOS app (Firebase Analytics, `mobile/src/lib/analytics.ts`):** the same funnel events plus `guest_start`,
`guest_convert` and `guest_limit_hit`, and the `is_guest` user property.

## Adding an event

- A new API endpoint is recorded automatically as `api_action`. Give it a name by adding its
  `(method, route template)` to `EVENTS` in `backend/app/observability/analytics.py`, and use
  `annotate(request, ...)` in the handler for properties only it knows.
- A UI-only action: add it to the `Events` type in `frontend/src/lib/analytics.ts` and call `track()`.

The free PostHog plan covers 1M events and 5,000 web recordings a month. Set a billing limit in the project
settings so it never charges.
