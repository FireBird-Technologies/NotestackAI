import logging
import threading
import time
import uuid
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from app.config import settings
from app.llm.languages import HEADER as APP_LANGUAGE_HEADER
from app.llm.languages import use_app_language
from app.llm.provider import configure_default
from app.observability import analytics, posthog_client
from app.routers import (
    artifacts,
    auth,
    billing,
    jobs,
    launchpad,
    mcp_oauth,
    memory,
    meta,
    notebooks,
    outbound_mcp,
    reports,
    resurface,
    share,
    sources,
    storage,
    support,
    topics,
    unsubscribe,
    video_edit,
    video_styles,
    video_voices,
    videos,
    voice,
)
from app.routers import settings as settings_router
from app.services import wake
from app.services.error_alerts import report_server_error
from app.services.storage import storage as store

log = logging.getLogger("notestack")


def _drop_color_message(record: logging.LogRecord) -> bool:
    """litellm (via dspy) adds a secret redaction filter to uvicorn.error that formats the message
    and clears record.args. uvicorn's colored formatter then swaps in its color_message template
    and prints it with no args ("Uvicorn running on %s://%s:%d"). Without the template it prints
    the already formatted, redacted message."""
    record.__dict__.pop("color_message", None)
    return True


logging.getLogger("uvicorn.error").addFilter(_drop_color_message)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(level=logging.INFO)
    configure_default()
    if settings.env == "development" and (settings.r2_endpoint_url or settings.use_local_storage):
        try:
            store.ensure_bucket()  # MinIO or the local storage folder
        except Exception:
            log.warning("could not ensure local bucket", exc_info=True)
    stop = threading.Event()
    if settings.worker_in_api:
        from app.worker import start_background

        start_background(stop)
        log.info("worker running inside the API (RUN_WORKER_IN_API)")
    async with AsyncExitStack() as stack:
        server = getattr(app.state, "mcp_server", None)
        if server is not None:  # the MCP app is not mounted, so its own lifespan never runs: the API starts it
            await stack.enter_async_context(server.session_manager.run())
        yield
    stop.set()
    posthog_client.shutdown()  # send the product analytics events still queued


app = FastAPI(title="Notestack API", version="0.1.0", lifespan=lifespan)

# Health checks and probes do not count as someone using Notestack, so they never keep the worker (and Neon) awake.
_NO_WAKE = {"/api/health", "/", "/favicon.ico", "/robots.txt", "/.well-known/openai-apps-challenge"}


@app.middleware("http")
async def wake_idle_worker(request: Request, call_next):
    """A request means someone is here: bring an idle worker back (app/services/wake.py)."""
    if request.url.path not in _NO_WAKE and request.method != "OPTIONS":
        wake.wake(min_interval=5)
    return await call_next(request)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def app_language(request: Request, call_next):
    # The mobile app's interface language (llm/languages.py): AI output made for this request follows it.
    with use_app_language(request.headers.get(APP_LANGUAGE_HEADER)):
        return await call_next(request)


@app.middleware("http")
async def request_id(request: Request, call_next):
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    start = time.perf_counter()

    def alert(status: int, exc: BaseException | None = None) -> None:
        route = request.scope.get("route")
        report_server_error(
            method=request.method, path=request.url.path, route=getattr(route, "path", None), status=status,
            request_id=rid, query_keys=list(request.query_params.keys()),  # keys only: values can be tokens
            client=request.client.host if request.client else None, user_agent=request.headers.get("user-agent"),
            duration_ms=(time.perf_counter() - start) * 1000, exc=exc,
        )

    def track(status: int) -> None:
        # The signed-in user's action as a product analytics event (observability/analytics.py); never fails a request.
        try:
            analytics.record(request, status, (time.perf_counter() - start) * 1000)
        except Exception:
            log.warning("analytics event failed", exc_info=True)

    try:
        response = await call_next(request)
    except Exception as exc:  # unhandled: the server answers 500
        alert(500, exc)
        track(500)
        raise
    if response.status_code >= 500:
        alert(response.status_code)
    track(response.status_code)
    response.headers["x-request-id"] = rid
    log.info("%s %s %s %.0fms rid=%s", request.method, request.url.path, response.status_code,
             (time.perf_counter() - start) * 1000, rid)
    return response


@app.get("/api/health")
def health():
    return {"ok": True, "llm": settings.llm_model, "billing_enabled": settings.billing_enabled}


@app.get("/.well-known/openai-apps-challenge", response_class=PlainTextResponse)
def openai_apps_challenge():
    """Domain verification for OpenAI apps: the token from the developer portal, as plain text."""
    if not settings.openai_apps_challenge:
        raise HTTPException(404)
    return settings.openai_apps_challenge.strip()


# video_templates (custom templates) is switched off: users pick only from the built-in templates.
for r in (auth, billing, storage, sources, notebooks, artifacts, jobs, unsubscribe, topics, voice, resurface,
          launchpad, videos, video_edit, video_voices, video_styles, settings_router, memory, support, reports, share,
          mcp_oauth, outbound_mcp, meta):
    app.include_router(r.router)
app.include_router(sources.documents_router)
app.include_router(launchpad.links_router)
if settings.use_local_storage:
    app.include_router(storage.local_router)
if settings.mcp_enabled:
    from app.mcp.server import McpRoutes, build_app

    app.state.mcp_server, app.state.mcp_asgi = build_app()  # building the app creates the session manager the lifespan starts
    app.add_middleware(McpRoutes)
