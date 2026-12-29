import os
import tempfile

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ["STORAGE_BACKEND"] = "local"
os.environ["LOCAL_STORAGE_DIR"] = tempfile.mkdtemp(prefix="notestack-storage-")
os.environ["CORPUS_CACHE_DIR"] = tempfile.mkdtemp(prefix="notestack-corpus-")
os.environ["RUN_WORKER_IN_API"] = "false"
os.environ["WORKER_WAKE_FILE"] = os.path.join(tempfile.mkdtemp(prefix="notestack-wake-"), "worker-wake")
os.environ["LLM_API_KEY"] = ""
os.environ["ELEVENLABS_API_KEY"] = ""
os.environ["FIRECRAWL_API_KEY"] = ""
os.environ["R2_PREFIX"] = ""
os.environ["TYPESAFE_API_KEY"] = ""
# The chat speed features make direct model calls the dspy fakes cannot see; tests turn them on one at a time.
os.environ["CHAT_STREAM_ANSWERS"] = "false"
os.environ["CHAT_FAST_PATH"] = "false"
os.environ["CHAT_PARALLEL_PARTS"] = "false"
os.environ["CHAT_ANSWER_CACHE_DAYS"] = "0"
os.environ["CORPUS_SYNC_TTL_SECONDS"] = "0"
# Every name the settings accept for these, so a key exported in the shell under another name cannot get through.
for _name in ("STRIPE_SECRET_KEY", "STRIPE_API_KEY", "STRIPE_SECRET", "STRIPE_WEBHOOK_SECRET",
              "STRIPE_WEBHOOK_SIGNING_SECRET", "STRIPE_SIGNING_SECRET"):
    os.environ[_name] = ""
os.environ["STRIPE_PRICE_WRITER_MONTHLY"] = ""
os.environ["STRIPE_PRICE_WRITER_ANNUAL"] = ""
os.environ["STRIPE_PRICE_STUDIO_MONTHLY"] = ""
os.environ["STRIPE_PRICE_STUDIO_ANNUAL"] = ""
# Guests: no test asks Apple, and the limits tested are the defaults, whatever the developer's own .env says.
for _name in ("DEVICECHECK_KEY_ID", "DEVICECHECK_PRIVATE_KEY"):
    os.environ[_name] = ""
for _name, _value in (("GUEST_MODE_ENABLED", "true"), ("GUEST_EPOCH", "1"), ("GUEST_DAILY_CAP", "1000"),
                      ("GUEST_DAILY_CAP_UNVERIFIED", "1000"), ("DEVICECHECK_DEVELOPMENT", "false")):
    os.environ[_name] = _value
os.environ["B2V_API_BASE_URL"] = ""
os.environ["B2V_API_KEY"] = ""
os.environ.setdefault("EMAIL_PROVIDER", "console")
os.environ.setdefault("JWT_SECRET", "test-secret-that-is-at-least-32-bytes-long")
os.environ.setdefault("BILLING_ENABLED", "false")
os.environ.setdefault("MCP_ENABLED", "true")
# The addresses tests assume, whatever the developer's own .env says (it may point at an ngrok tunnel).
os.environ["API_URL"] = "http://localhost:8000"
os.environ["FRONTEND_URL"] = "http://localhost:5173"
os.environ["SOCIAL_REVIEW_ALLOWED_EMAILS"] = "*"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.models  # noqa: E402,F401
from app.db import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services.email import ConsoleEmailProvider  # noqa: E402


@pytest.fixture()
def session_factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture()
def db_session(session_factory):
    session = session_factory()
    yield session
    session.close()


@pytest.fixture()
def run_jobs(session_factory, db_session):
    """Drain the queue the way the worker does, in process. Returns the jobs that ran."""
    from app.models import Job
    from app.services.jobs import claim_next
    from app.worker import run_job

    def drain(limit: int = 50) -> list:
        ran = []
        for _ in range(limit):
            with session_factory() as db:
                job_id = claim_next(db, "test")
            if not job_id:
                break
            run_job(job_id, session_factory=session_factory)
            ran.append(job_id)
        db_session.expire_all()
        return [db_session.get(Job, j) for j in ran]

    return drain


@pytest.fixture(autouse=True)
def never_reach_stripe(monkeypatch):
    """No test can talk to the real Stripe account: building a real client fails loudly. A test that needs Stripe swaps in
    a fake (`monkeypatch.setattr(stripe_billing, "client", lambda: fake)`), which never builds one."""
    import stripe

    def blocked(*_args, **_kwargs):
        raise RuntimeError("A test tried to create a real Stripe client. Use a fake one (see tests/test_stripe_billing.py).")

    monkeypatch.setattr(stripe, "StripeClient", blocked)


@pytest.fixture(autouse=True)
def never_reach_langfuse(monkeypatch):
    """No test sends traces or scores to a real Langfuse project, even when .env holds LANGFUSE keys. A test that needs
    Langfuse swaps in a fake client (tests/test_chat_observability.py)."""
    from app.config import settings
    from app.observability import langfuse_client

    monkeypatch.setattr(settings, "langfuse_public_key", "")
    monkeypatch.setattr(settings, "langfuse_secret_key", "")
    langfuse_client.reset_for_tests()
    yield
    langfuse_client.reset_for_tests()


@pytest.fixture(autouse=True)
def never_reach_posthog(monkeypatch):
    """No test sends product analytics to a real PostHog project, even when .env holds POSTHOG_API_KEY. A test that
    needs events swaps in a fake client (tests/test_analytics.py)."""
    from app.config import settings
    from app.observability import posthog_client

    monkeypatch.setattr(settings, "posthog_api_key", "")
    posthog_client.reset_for_tests()
    yield
    posthog_client.reset_for_tests()


@pytest.fixture(autouse=True)
def offline_dns(monkeypatch):
    """Names resolve to a public address and nothing touches the network: tests use hosts like ada.example.com."""
    import ipaddress

    from app.services import safe_http

    def resolve(host, port):
        try:
            ipaddress.ip_address(host)
            return [host]
        except ValueError:
            return ["127.0.0.1"] if host == "localhost" else ["93.184.216.34"]

    monkeypatch.setattr(safe_http, "_resolve", resolve)


@pytest.fixture()
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    ConsoleEmailProvider.sent.clear()
    yield TestClient(app)  # no context manager: skips lifespan
    app.dependency_overrides.clear()


def last_code() -> str:
    import re

    return re.search(r"\b(\d{6})\b", ConsoleEmailProvider.sent[-1].text).group(1)
