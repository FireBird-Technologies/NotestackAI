"""The worker goes idle so Neon can suspend, and comes back for activity or anything due."""

import os
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app import worker
from app.config import settings
from app.db import Base
from app.models import CalendarItem, Workspace
from app.services import jobs as q
from app.services import wake


@pytest.fixture()
def factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture()
def ws(factory):
    with factory() as db:
        w = Workspace(name="w", owner_id=uuid.uuid4())
        db.add(w)
        db.commit()
        return w.id


@pytest.fixture(autouse=True)
def wake_file(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "worker_wake_file", str(tmp_path / "worker-wake"))
    monkeypatch.setattr(wake, "_seen_mtime", None)
    monkeypatch.setattr(wake, "_last_touch", 0.0)
    wake.woken()  # start from a clean signal
    return tmp_path / "worker-wake"


@pytest.fixture()
def cleanup_far_off(monkeypatch):
    """The daily cleanup is not due soon, so only the data decides how long the worker may idle."""
    task = next(t for t in worker.PERIODIC if t.name == "daily_cleanup")
    monkeypatch.setattr(task, "next_at", time.monotonic() + 10 * 24 * 3600)


def test_wake_in_process_and_through_the_file(wake_file):
    assert wake.woken() is False
    wake.wake()
    assert wake.woken() is True
    assert wake.woken() is False  # consumed
    # another container touches the file: the mtime changes, the event in this process does not
    wake_file.touch()
    later = time.time() + 5
    os.utime(wake_file, (later, later))
    assert wake.woken() is True
    assert wake.woken() is False


def test_new_job_wakes_the_worker(factory, ws):
    with factory() as db:
        q.create_job(db, ws, "ingest", {})
    assert wake.woken() is True


def test_idle_until_the_cap_with_nothing_due(factory, cleanup_far_off, monkeypatch):
    monkeypatch.setattr(settings, "worker_idle_max_seconds", 3600)
    assert worker.idle_seconds(factory) == pytest.approx(3600)


def test_idle_until_the_next_scheduled_post_or_delayed_job(factory, ws, cleanup_far_off):
    now = datetime.now(UTC)
    with factory() as db:
        db.add(CalendarItem(workspace_id=ws, platform="x", scheduled_at=now + timedelta(minutes=10), status="scheduled"))
        db.add(CalendarItem(workspace_id=ws, platform="x", scheduled_at=now - timedelta(days=1), status="posted"))
        db.commit()
    assert worker.idle_seconds(factory) == pytest.approx(600, abs=5)
    with factory() as db:
        q.create_job(db, ws, "ingest", {}, run_after=now + timedelta(minutes=5))
    assert worker.idle_seconds(factory) == pytest.approx(300, abs=5)


def test_idle_sleep_ends_on_activity(monkeypatch):
    monkeypatch.setattr(settings, "worker_poll_seconds", 0.05)
    threading.Timer(0.2, wake.wake).start()
    started = time.monotonic()
    assert worker.sleep_while_idle(threading.Event(), 30) is True
    assert time.monotonic() - started < 5


def test_idle_sleep_ends_when_something_is_due(monkeypatch):
    monkeypatch.setattr(settings, "worker_poll_seconds", 0.05)
    assert worker.sleep_while_idle(threading.Event(), 0.2) is False


def test_requests_wake_the_worker_but_health_checks_do_not(client):
    client.get("/api/health")
    assert wake.woken() is False
    client.get("/api/auth/me")
    assert wake.woken() is True


def test_loop_stops_querying_while_idle_and_resumes_on_wake(monkeypatch):
    """The point of it all: no database queries while idle (claims stop), and they start again on activity."""
    claims = []

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    class FakeEngine:
        class dialect:  # noqa: N801
            name = "postgresql"

    monkeypatch.setattr(worker, "engine", FakeEngine)
    monkeypatch.setattr(worker, "SessionLocal", FakeSession)
    monkeypatch.setattr(worker, "claim_next", lambda db, worker_id: claims.append(time.monotonic()))
    monkeypatch.setattr(worker, "run_periodic", lambda now: None)
    monkeypatch.setattr(worker, "idle_seconds", lambda: 60)
    monkeypatch.setattr(settings, "worker_poll_seconds", 0.02)
    monkeypatch.setattr(settings, "worker_idle_after_seconds", 0.2)

    stop = threading.Event()
    loop = threading.Thread(target=worker.run_loop, args=(stop, "test"), daemon=True)
    loop.start()
    try:
        time.sleep(0.6)  # polls for 0.2 s, then goes idle
        idle_count = len(claims)
        assert idle_count > 3
        time.sleep(0.5)
        assert len(claims) == idle_count  # idle: not a single query
        wake.wake()
        time.sleep(0.15)
        assert len(claims) > idle_count  # woken: polling again
    finally:
        stop.set()
        loop.join(5)


def test_idle_wakes_for_an_unfinished_account_erase(factory, cleanup_far_off):
    from app.models import User

    now = datetime.now(UTC)
    with factory() as db:
        db.add(User(email="gone@example.com", name="Gone", auth_provider="apple", deleted_at=now, erase_requested_at=now))
        db.commit()
    assert worker.idle_seconds(factory) == pytest.approx(300)
