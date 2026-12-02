"""Product analytics: every signed-in action reaches PostHog as one event on the user's id, with readable names,
the browser session, where it came from, and no writer's text. Nothing is sent without a key."""

import pytest

from app.config import settings
from app.observability import analytics
from app.observability import posthog_client as ph
from tests.test_memory import _signup


class FakePostHog:
    def __init__(self):
        self.events: list[dict] = []

    def capture(self, event, distinct_id=None, properties=None, **_):
        self.events.append({"event": event, "distinct_id": distinct_id, "properties": properties or {}})

    def set(self, distinct_id=None, properties=None, **_):
        self.events.append({"event": "$set", "distinct_id": distinct_id, "properties": properties or {}})

    def named(self, name):
        return [e for e in self.events if e["event"] == name]


@pytest.fixture()
def posthog(monkeypatch):
    fake = FakePostHog()
    monkeypatch.setattr(settings, "posthog_api_key", "phc_test")
    monkeypatch.setattr(ph, "_client", fake)
    return fake


def _me(client, auth):
    return client.get("/api/auth/me", headers=auth).json()["id"]


# The route table


def test_listed_routes_get_their_names_and_unlisted_changes_are_still_recorded():
    assert analytics.event_name("POST", "/api/notebooks/{notebook_id}/chat") == "chat_message_sent"
    assert analytics.event_name("POST", "/api/artifacts/generate") == "artifact_generated"
    assert analytics.event_name("post", "/api/notebooks") == "notebook_created"
    assert analytics.event_name("POST", "/api/something/new") == "api_action"  # a new endpoint is tracked on day one
    assert analytics.event_name("DELETE", "/api/something/{thing_id}") == "api_action"


def test_page_loads_polling_and_housekeeping_are_not_recorded():
    assert analytics.event_name("GET", "/api/notebooks") is None
    assert analytics.event_name("GET", "/api/jobs/{job_id}") is None
    assert analytics.event_name("POST", "/api/videos/widget-status") is None
    assert analytics.event_name("POST", "/api/auth/refresh") is None
    assert analytics.event_name("POST", "/api/internal/jobs/{job_id}/progress") is None
    assert analytics.event_name("POST", "/api/auth/email/register/start") is None  # no user yet
    assert analytics.event_name("GET", "/api/artifacts/{artifact_id}/report.pdf") is None  # the app records downloads


# Requests


def test_without_a_key_nothing_is_sent(client, monkeypatch):
    import posthog

    built = []
    monkeypatch.setattr(posthog, "Posthog", lambda *a, **k: built.append(1))  # what would connect to PostHog
    auth = _signup(client, "ada@example.com")
    assert client.post("/api/notebooks", json={"title": "Essays"}, headers=auth).status_code == 200
    assert built == [] and ph.client() is None


def test_sign_up_then_every_action_is_an_event_on_the_users_id(client, posthog):
    auth = _signup(client, "ada@example.com")
    uid = _me(client, auth)
    signed_up = posthog.named("user_signed_up")
    assert len(signed_up) == 1 and signed_up[0]["distinct_id"] == uid
    assert signed_up[0]["properties"]["$set"]["email"] == "ada@example.com"
    assert "signup_at" in signed_up[0]["properties"]["$set_once"]

    headers = {**auth, "X-POSTHOG-SESSION-ID": "sess-1"}
    nb = client.post("/api/notebooks", json={"title": "Essays"}, headers=headers).json()
    client.patch(f"/api/notebooks/{nb['id']}", json={"title": "Essays 2"}, headers=headers)
    client.put("/api/memory/tone", json={"value": "warm"}, headers=headers)

    (created,) = posthog.named("notebook_created")
    p = created["properties"]
    assert created["distinct_id"] == uid
    assert p["$session_id"] == "sess-1"  # joins the browser's session and its replay
    assert p["source"] == "web" and p["success"] is True and p["from"] == "new"
    assert p["route"] == "/api/notebooks"
    assert "first_notebook_at" in p["$set_once"]
    assert "Essays" not in str(p)  # titles are the writer's words: never sent

    (renamed,) = posthog.named("notebook_updated")
    assert renamed["properties"]["notebook_id"] == nb["id"]
    assert "$set_once" not in renamed["properties"]
    assert len(posthog.named("memory_saved")) == 1


def test_failures_are_recorded_with_their_kind(client, posthog):
    auth = _signup(client, "ada@example.com")
    client.delete("/api/notebooks/00000000-0000-0000-0000-000000000000", headers=auth)
    (deleted,) = posthog.named("notebook_deleted")
    assert deleted["properties"]["success"] is False
    assert deleted["properties"]["error"] == "not_found"
    assert "$set_once" not in deleted["properties"]


def test_signed_out_requests_are_not_recorded(client, posthog):
    client.post("/api/notebooks", json={"title": "x"})
    assert posthog.named("notebook_created") == []


def test_mcp_and_mobile_calls_say_where_they_came_from(client, posthog):
    auth = _signup(client, "ada@example.com")
    client.post("/api/notebooks", json={"title": "a"}, headers={**auth, "X-Notestack-Client": "mcp"})
    client.post("/api/notebooks", json={"title": "b"}, headers={**auth, "X-Client-Platform": "ios"})
    mcp, ios = posthog.named("notebook_created")
    assert mcp["properties"]["source"] == "mcp"
    assert ios["properties"]["source"] == "mobile" and ios["properties"]["client"] == "ios"


def test_login_and_logout(client, posthog):
    auth = _signup(client, "ada@example.com")
    client.post("/api/auth/email/login", json={"email": "ada@example.com", "password": "stardust-42"})
    client.post("/api/auth/logout", headers=auth)
    assert len(posthog.named("user_logged_in")) == 1
    assert len(posthog.named("user_logged_out")) == 1


def test_annotations_reach_the_event(client, posthog):
    from starlette.requests import Request

    request = Request({"type": "http", "method": "POST", "path": "/", "headers": []})
    analytics.annotate(request, artifact_type="quiz")
    analytics.annotate(request, notebook_id="n1")
    assert request.state.analytics == {"artifact_type": "quiz", "notebook_id": "n1"}


def test_plan_changes(posthog):
    from app.services.billing import track_plan_change

    track_plan_change("u1", "free", "pro", provider="stripe", status="active")
    track_plan_change("u1", "pro", "pro", provider="stripe", status="active")  # a renewal: no change
    track_plan_change("u1", "pro", "free", provider="stripe", status="canceled")
    assert [e["event"] for e in posthog.events] == ["subscription_started", "subscription_canceled"]
    assert posthog.events[0]["properties"]["$set"] == {"plan": "pro"}


def test_a_handlers_own_properties_reach_its_event(client, posthog):
    auth = _signup(client, "ada@example.com")
    client.post("/api/artifacts/generate", json={"type": "quiz"}, headers=auth)  # no notebook: refused, still recorded
    (generated,) = posthog.named("artifact_generated")
    assert generated["properties"]["artifact_type"] == "quiz"
    assert generated["properties"]["success"] is False
    assert "$set_once" not in generated["properties"]  # a refused request is not a first artifact


def _artifact(db_session, type_="flashcards"):
    from app.models import Artifact, Workspace

    ws = db_session.query(Workspace).one()
    a = Artifact(workspace_id=ws.id, type=type_, status="done", content_json={"title": "Cards"})
    db_session.add(a)
    db_session.commit()
    return a


def test_actions_on_an_artifact_say_its_type_even_a_delete(client, posthog, db_session):
    auth = _signup(client, "ada@example.com")
    a = _artifact(db_session)
    assert client.delete(f"/api/artifacts/{a.id}", headers=auth).status_code < 300
    (deleted,) = posthog.named("artifact_deleted")
    assert deleted["properties"]["artifact_type"] == "flashcards"  # read before it was gone
    assert deleted["properties"]["artifact_id"] == str(a.id)


def test_video_routes_are_videos(client, posthog):
    auth = _signup(client, "ada@example.com")
    client.delete("/api/videos/00000000-0000-0000-0000-000000000000", headers=auth)
    (deleted,) = posthog.named("video_deleted")
    assert deleted["properties"]["artifact_type"] == "video"


def test_an_artifact_the_chat_starts_is_recorded_with_its_type(client, posthog, db_session):
    from app.pipeline import internal_artifact_tools as tools

    auth = _signup(client, "ada@example.com")
    uid = _me(client, auth)
    a = _artifact(db_session, "quiz")
    tools._track_started(db_session, a.workspace_id, a)
    (started,) = posthog.named("artifact_generated")
    assert started["distinct_id"] == uid
    assert started["properties"]["artifact_type"] == "quiz" and started["properties"]["via"] == "chat"
    assert "first_artifact_at" in started["properties"]["$set_once"]
