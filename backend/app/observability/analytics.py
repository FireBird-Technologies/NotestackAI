"""Every action a signed-in user takes through the API, as a PostHog event (posthog_client.py).

One middleware (main.py) records each request once the route has answered. The route's (method, path template) is
looked up in EVENTS for a readable name. Any change not listed (POST/PUT/PATCH/DELETE) is still recorded, as
`api_action` with its route, so a new endpoint is tracked from the day it ships. A GET is recorded only when listed:
most are page loads and polling, which the web app already records as page views. Downloads are recorded by the
app too, since a preview fetches the same files.

The user comes from get_current_user (app/auth.py), which notes who the request was signed in as, so only requests
that passed authentication are recorded. Handlers add what only they know (an artifact's type, whether a chat is new)
with `annotate()`. Properties are ids, kinds and counts, never what a writer wrote."""

from typing import Any

from starlette.requests import Request

from app.observability import posthog_client as ph

USER_KEY = "analytics_user"
EXTRA_KEY = "analytics"

SESSION_HEADER = "x-posthog-session-id"  # the browser's PostHog session, sent by the web app
CLIENT_HEADER = "x-notestack-client"  # "mcp" on the MCP tools' loopback calls
PLATFORM_HEADER = "x-client-platform"  # ios / android from the mobile app

# (method, route template) -> event name. None: never recorded (the client or another place records it, or it is
# housekeeping the user did not ask for).
EVENTS: dict[tuple[str, str], str | None] = {
    # Account (sign up and sign in are recorded in routers/auth.py, which knows the new user)
    ("POST", "/api/auth/logout"): "user_logged_out",
    ("POST", "/api/auth/delete-account"): "account_deleted",
    ("POST", "/api/auth/refresh"): None,
    # Billing (subscriptions are recorded from the webhooks)
    ("POST", "/api/billing/checkout"): "checkout_started",
    ("POST", "/api/billing/portal"): "billing_portal_opened",
    ("POST", "/api/billing/confirm"): "checkout_confirmed",
    ("POST", "/api/billing/iap/sync"): None,
    ("POST", "/api/billing/webhook"): None,
    ("POST", "/api/billing/revenuecat/webhook"): None,
    # Uploads: the source or post they become is the event
    ("POST", "/api/storage/uploads"): None,
    ("POST", "/api/storage/uploads/{upload_id}/complete"): None,
    # Sources
    ("POST", "/api/sources"): "source_added",
    ("POST", "/api/sources/url"): "source_added",
    ("POST", "/api/sources/upload"): "source_added",
    ("POST", "/api/sources/notebooklm"): "source_added",
    ("POST", "/api/sources/{source_id}/sync"): "source_synced",
    ("DELETE", "/api/sources/{source_id}"): "source_removed",
    ("DELETE", "/api/documents/{document_id}"): "post_deleted",
    # Notebooks
    ("POST", "/api/notebooks"): "notebook_created",
    ("POST", "/api/notebooks/from-topic/{topic_id}"): "notebook_created",
    ("POST", "/api/notebooks/archive"): None,  # the app makes sure "All posts" exists on every Notebooks page load
    ("PATCH", "/api/notebooks/{notebook_id}"): "notebook_updated",
    ("DELETE", "/api/notebooks/{notebook_id}"): "notebook_deleted",
    ("POST", "/api/notebooks/{notebook_id}/documents"): "notebook_posts_added",
    ("DELETE", "/api/notebooks/{notebook_id}/documents/{document_id}"): "notebook_post_removed",
    ("PATCH", "/api/notebooks/{notebook_id}/connectors/{connection_id}"): "notebook_connector_updated",
    # Chat
    ("POST", "/api/notebooks/{notebook_id}/chat"): "chat_message_sent",
    ("PUT", "/api/notebooks/messages/{message_id}/feedback"): "chat_answer_rated",
    ("DELETE", "/api/notebooks/chats/{chat_id}"): "chat_deleted",
    # Artifacts
    ("POST", "/api/artifacts/generate"): "artifact_generated",
    ("PUT", "/api/artifacts/{artifact_id}/feedback"): "artifact_rated",
    ("PATCH", "/api/artifacts/{artifact_id}"): "artifact_edited",
    ("PUT", "/api/artifacts/{artifact_id}/deck"): "slide_deck_edited",
    ("POST", "/api/artifacts/{artifact_id}/deck-preview"): None,  # every keystroke of the deck editor
    ("DELETE", "/api/artifacts/{artifact_id}"): "artifact_deleted",
    ("POST", "/api/artifacts/{artifact_id}/retry"): "artifact_retried",
    ("POST", "/api/artifacts/{artifact_id}/render"): "artifact_rendered",
    ("POST", "/api/reports/suggest"): None,  # fetched ahead by the app; opening the dialog is studio_option_open
    ("POST", "/api/reports/{artifact_id}/blocks"): "report_block_added",
    ("DELETE", "/api/reports/{artifact_id}/blocks/{block_id}"): "report_block_removed",
    # Sharing
    ("POST", "/api/artifacts/{artifact_id}/share"): "share_created",
    ("PATCH", "/api/artifacts/{artifact_id}/share"): "share_updated",
    ("DELETE", "/api/artifacts/{artifact_id}/share"): "share_removed",
    # Videos
    ("POST", "/api/videos"): "video_created",
    ("POST", "/api/videos/batch"): "video_created",
    ("POST", "/api/videos/upload"): "video_uploaded",
    ("POST", "/api/videos/focus-topics"): None,  # fetched ahead by the video dialog
    ("POST", "/api/videos/widget-status"): None,  # polling
    ("DELETE", "/api/videos/{artifact_id}"): "video_deleted",
    ("POST", "/api/videos/{artifact_id}/script/approve"): "video_script_approved",
    ("POST", "/api/videos/{artifact_id}/script/scenes/{scene_id}/narration-preview"): "video_narration_previewed",
    ("POST", "/api/videos/{artifact_id}/p/{path:path}"): "video_edited",
    ("PUT", "/api/videos/{artifact_id}/p/{path:path}"): "video_edited",
    ("PATCH", "/api/videos/{artifact_id}/p/{path:path}"): "video_edited",
    ("DELETE", "/api/videos/{artifact_id}/p/{path:path}"): "video_edited",
    ("POST", "/api/video-voices/saved"): "video_voice_saved",
    ("DELETE", "/api/video-voices/saved/{voice_id}"): "video_voice_removed",
    ("POST", "/api/video-styles"): "video_style_created",
    ("POST", "/api/video-styles/ai-draft"): "video_style_drafted",
    ("PATCH", "/api/video-styles/{style_id}"): "video_style_updated",
    ("DELETE", "/api/video-styles/{style_id}"): "video_style_deleted",
    # Voice
    ("PUT", "/api/voice"): "voice_updated",
    ("POST", "/api/voice/build"): "voice_built",
    ("POST", "/api/voice/library/add"): "voice_library_added",
    ("POST", "/api/voice/preview"): "voice_previewed",
    ("POST", "/api/voice/design"): "voice_designed",
    ("POST", "/api/voice/design/save"): "voice_design_saved",
    ("POST", "/api/voice/consent"): "voice_consent_given",
    ("DELETE", "/api/voice/consent"): "voice_consent_revoked",
    # Topics, resurfacing
    ("POST", "/api/topics/rebuild"): "topics_rebuilt",
    ("POST", "/api/resurface/scan"): "resurface_scanned",
    # Launchpad (social posting)
    ("POST", "/api/launchpad/assist"): "launchpad_assist_used",
    ("POST", "/api/calendar"): "launchpad_post_scheduled",
    ("PATCH", "/api/calendar/{item_id}"): "launchpad_post_updated",
    ("DELETE", "/api/calendar/{item_id}"): "launchpad_post_deleted",
    ("POST", "/api/calendar/{item_id}/publish"): "launchpad_post_published",
    ("POST", "/api/launchpad/uploads"): "launchpad_media_uploaded",
    ("POST", "/api/social/bluesky"): "social_account_connected",
    ("POST", "/api/social/{platform}/start"): "social_connect_started",
    ("POST", "/api/social/complete"): "social_account_connected",
    ("DELETE", "/api/social/accounts/{account_id}"): "social_account_disconnected",
    # Settings, memory, support
    ("PATCH", "/api/settings"): "settings_updated",
    ("PUT", "/api/memory/{key}"): "memory_saved",
    ("DELETE", "/api/memory/{key}"): "memory_deleted",
    ("POST", "/api/support/chat/stream"): "support_chat_sent",
    ("POST", "/api/support/escalate"): "support_escalated",
    # Apps connected to Notestack (MCP) and connected from it
    ("POST", "/api/mcp/widget-state"): None,
    ("POST", "/api/mcp/requests/{request_id}/decision"): "mcp_connection_decided",
    ("DELETE", "/api/mcp/grants/{grant_id}"): "mcp_connection_revoked",
    ("POST", "/api/outbound-mcp/connections"): "connector_added",
    ("PATCH", "/api/outbound-mcp/connections/{connection_id}"): "connector_updated",
    ("DELETE", "/api/outbound-mcp/connections/{connection_id}"): "connector_removed",
    ("POST", "/api/outbound-mcp/connections/{connection_id}/revoke"): "connector_revoked",
    ("POST", "/api/outbound-mcp/connections/{connection_id}/refresh"): "connector_refreshed",
    ("POST", "/api/outbound-mcp/connections/{connection_id}/oauth/start"): "connector_auth_started",
    ("POST", "/api/outbound-mcp/composio/start"): "connector_auth_started",
    ("POST", "/api/outbound-mcp/connections/{connection_id}/composio/start"): "connector_auth_started",
    ("POST", "/api/outbound-mcp/connections/{connection_id}/composio/complete"): "connector_auth_completed",
    ("POST", "/api/outbound-mcp/connections/{connection_id}/widgets/tools/{tool_name}"): "connector_tool_used",
}

# Fixed properties for routes that share an event name, so they can be told apart.
ROUTE_PROPS: dict[tuple[str, str], dict[str, Any]] = {
    ("POST", "/api/sources"): {"kind": "feed"},
    ("POST", "/api/sources/url"): {"kind": "url"},
    ("POST", "/api/sources/upload"): {"kind": "file"},
    ("POST", "/api/sources/notebooklm"): {"kind": "notebooklm"},
    ("POST", "/api/notebooks"): {"from": "new"},
    ("POST", "/api/notebooks/from-topic/{topic_id}"): {"from": "topic"},
    ("POST", "/api/videos"): {"kind": "single"},
    ("POST", "/api/videos/batch"): {"kind": "batch"},
}

# The first time a person does each of these, kept on the person ($set_once leaves an earlier value alone), so
# "signed up but never chatted" is a cohort on a missing property.
FIRSTS = {
    "notebook_created": "first_notebook_at",
    "source_added": "first_source_at",
    "chat_message_sent": "first_chat_at",
    "artifact_generated": "first_artifact_at",
    "video_created": "first_video_at",
    "share_created": "first_share_at",
}

# Path parameters that are ids worth filtering on. Others (a file path, a token) are left out.
_ID_PARAMS = {"notebook_id", "artifact_id", "source_id", "document_id", "chat_id", "message_id", "topic_id",
              "item_id", "connection_id", "style_id", "block_id", "scene_id", "platform", "ext", "tool_name"}


def event_name(method: str, route: str) -> str | None:
    """The event for a request to `route`, or None when it is not recorded."""
    key = (method.upper(), route)
    if key in EVENTS:
        return EVENTS[key]
    if method.upper() in ("GET", "HEAD", "OPTIONS"):
        return None
    if not route.startswith("/api/") or route.startswith(("/api/auth/", "/api/internal/", "/api/public/")):
        return None  # sign in screens, the worker's own calls and public pages have no signed-in action to record
    return "api_action"


def note_user(request: Request, user: Any) -> None:
    """Called by get_current_user: who this request is signed in as."""
    try:
        setattr(request.state, USER_KEY, {"id": str(user.id), "is_guest": _is_guest(user)})
    except Exception:
        pass


def annotate(request: Request | None, **properties: Any) -> None:
    """Add properties to this request's event (ids, kinds, counts: never what a writer wrote)."""
    if request is None:
        return
    try:
        extra = getattr(request.state, EXTRA_KEY, None) or {}
        extra.update(properties)
        setattr(request.state, EXTRA_KEY, extra)
    except Exception:
        pass


def annotate_missing(request: Request | None, **properties: Any) -> None:
    """Like annotate, without replacing what the handler already said (an artifact loaded on the way is not the one
    the request is about)."""
    if request is None:
        return
    extra = getattr(request.state, EXTRA_KEY, None) or {}
    annotate(request, **{k: v for k, v in properties.items() if k not in extra})


def client_of(request: Request) -> str:
    """Which app made the request: web, ios / android, or mcp (ChatGPT, Claude and other MCP clients)."""
    if request.headers.get(CLIENT_HEADER, "").lower() == "mcp":
        return "mcp"
    return request.headers.get(PLATFORM_HEADER, "").lower() or "web"


def record(request: Request, status: int, duration_ms: float) -> None:
    """The middleware's part: one event for a signed-in request, if its route is recorded."""
    if not ph.configured():
        return
    user = getattr(request.state, USER_KEY, None)
    route = getattr(request.scope.get("route"), "path", None)
    if not user or not route:
        return
    name = event_name(request.method, route)
    if not name:
        return
    params = request.scope.get("path_params") or {}
    client = client_of(request)
    props: dict[str, Any] = {
        "route": route,
        "method": request.method,
        "status_code": status,
        "success": status < 400,
        "duration_ms": round(duration_ms),
        "source": "mobile" if client in ("ios", "android") else client,
        "client": client,
        "is_guest": user.get("is_guest"),
        **{k: str(v) for k, v in params.items() if k in _ID_PARAMS},
        **ROUTE_PROPS.get((request.method, route), {}),
        **(getattr(request.state, EXTRA_KEY, None) or {}),
    }
    if "artifact_type" not in props and route.startswith("/api/videos"):
        props["artifact_type"] = "video"  # every artifact the video routes touch is a video
    if status >= 400:
        props["error"] = _error_kind(status)
    now = ph.now_iso()
    first = FIRSTS.get(name) if status < 400 else None
    ph.capture(user["id"], name, props, session_id=request.headers.get(SESSION_HEADER) or None,
               set={"last_active_at": now, "is_guest": user.get("is_guest")},
               set_once={first: now} if first else None)


def _error_kind(status: int) -> str:
    return {401: "unauthorized", 402: "plan_limit", 403: "forbidden", 404: "not_found", 409: "conflict",
            410: "gone", 413: "too_large", 422: "invalid", 429: "rate_limited"}.get(
        status, "server_error" if status >= 500 else "client_error")


def _is_guest(user: Any) -> bool:
    from app.models import AuthProvider

    return getattr(user, "auth_provider", None) == AuthProvider.GUEST
