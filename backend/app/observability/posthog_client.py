"""PostHog product analytics: what each signed-in user does, keyed by their user id.

The web app identifies the same id with posthog-js, so a person in PostHog holds both their page views, clicks and
session replays and these server events (which also catch what is done through the MCP apps). Optional in every way:
with no POSTHOG_API_KEY, or the `posthog` package missing, every helper here does nothing. The SDK batches events on a
background thread, so a capture never waits on the network, and a failure is logged and never reaches the user.

Properties are ids, kinds, counts and timings only, never what a writer wrote, read or named."""

import logging
import threading
import uuid
from datetime import UTC, datetime
from typing import Any

from app.config import settings

log = logging.getLogger(__name__)

_client: Any = None
_lock = threading.Lock()
_broken = False  # the package is missing or the client could not start: stay off for this process


def configured() -> bool:
    return bool(settings.posthog_api_key)


def client() -> Any:
    """The process's PostHog client, or None when off."""
    global _client, _broken
    if _broken or not configured():
        return None
    if _client is None:
        with _lock:
            if _client is None and not _broken:
                try:
                    from posthog import Posthog

                    _client = Posthog(settings.posthog_api_key, host=settings.posthog_host or None,
                                      super_properties={"environment": settings.env.lower()})
                except Exception:
                    log.warning("PostHog could not start; product analytics is off in this process", exc_info=True)
                    _broken = True
                    return None
    return _client


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def capture(user_id: uuid.UUID | str | None, event: str, properties: dict[str, Any] | None = None, *,
            session_id: str | None = None, set: dict[str, Any] | None = None,
            set_once: dict[str, Any] | None = None) -> None:
    """Record `event` for `user_id`. `set` / `set_once` update the person's properties (counts, first_*_at)."""
    if not user_id:
        return
    c = client()
    if c is None:
        return
    props: dict[str, Any] = {k: v for k, v in (properties or {}).items() if v is not None}
    if session_id:
        props["$session_id"] = session_id  # joins the browser session, so the event shows beside its replay
    if set:
        props["$set"] = set
    if set_once:
        props["$set_once"] = set_once
    try:
        c.capture(event, distinct_id=str(user_id), properties=props)
    except Exception:
        log.warning("PostHog capture failed for %s", event, exc_info=True)


def set_person(user_id: uuid.UUID | str | None, properties: dict[str, Any]) -> None:
    """Update a person's properties without recording an action."""
    if not user_id:
        return
    c = client()
    if c is None:
        return
    try:
        c.set(distinct_id=str(user_id), properties=properties)
    except Exception:
        log.warning("PostHog set failed", exc_info=True)


def reset_for_tests() -> None:
    global _client, _broken
    _client, _broken = None, False


def shutdown() -> None:
    """Send what is queued: at the end of the API's lifespan and of the worker."""
    c = _client
    if c is None:
        return
    try:
        c.shutdown()
    except Exception:
        log.warning("PostHog shutdown failed", exc_info=True)
