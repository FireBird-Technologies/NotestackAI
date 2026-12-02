import asyncio
import hashlib
import json
import logging
import random
import re
import time
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import load_only

from app.auth import Ctx, get_ctx
from app.chat_memory.context import load_chat_memory
from app.chat_memory.organize import forget_chat, queue_chat_memory
from app.chat_memory.tools import is_chat_path
from app.config import settings
from app.corpus import Corpus
from app.llm.provider import provider_name
from app.mcp_client.tools import load_external_tools, widget_is_displayable
from app.models import (
    Artifact,
    B2VVideo,
    Chat,
    Citation,
    Document,
    DocumentTopic,
    Message,
    MessageFeedback,
    Notebook,
    NotebookDocument,
    NotebookMcpConnection,
    OutboundMcpConnection,
    Source,
    Topic,
)
from app.observability import langfuse_client as lf
from app.observability.analytics import annotate
from app.pipeline.generate import ideas_fresh
from app.pipeline.research import (
    LastAnswer,
    ResearchResult,
    Turn,
    VerifiedCitation,
    outcome_of,
    refers_back,
    research,
)
from app.pipeline.trace import ChatTrace, use_trace
from app.routers.sources import list_columns, serialize_list_rows
from app.services import report_suggestions
from app.services.artifacts import latest_jobs, serialize_artifact
from app.services.jobs import create_job, record_usage
from app.services.memory import list_facts, profile_text
from app.services.notebook_titles import visible_notebook_title
from app.services.plans import GUEST_PLAN
from app.services.storage import storage
from app.services.usage import chat_quota, check_limit, record_chat_message

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/notebooks", tags=["notebooks"])


class NotebookIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str | None = None
    document_ids: list[uuid.UUID] = []


class NotebookPatch(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=300)
    description: str | None = None


class DocumentsIn(BaseModel):
    document_ids: list[uuid.UUID]


class NotebookConnectorPatch(BaseModel):
    enabled: bool


class ChatIn(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    chat_id: uuid.UUID | None = None
    # Retry: the assistant answer to run again. It and the question before it are deleted, then the question is asked
    # afresh (never from the answer cache, and not counted against the chat limit).
    retry_message_id: uuid.UUID | None = None
    label: str | None = Field(None, max_length=30)  # who is asking (an app over MCP): "Claude: <question>" titles the chat


def _get(ctx: Ctx, notebook_id: uuid.UUID) -> Notebook:
    nb = ctx.db.scalar(
        select(Notebook).where(Notebook.id == notebook_id, Notebook.workspace_id == ctx.workspace.id)
    )
    if not nb:
        raise HTTPException(404, "Notebook not found")
    return nb


def _input_title(title: str) -> str:
    """Normalize a submitted title and never persist a leaked internal selection key."""
    cleaned = visible_notebook_title(title)
    if not cleaned:
        raise HTTPException(422, "Give the notebook a name.")
    return cleaned


def _add_docs(ctx: Ctx, nb: Notebook, ids: list[uuid.UUID]) -> int:
    valid = set(ctx.db.scalars(
        # Locked posts (beyond the plan's post limit) have no corpus file and cannot join a notebook.
        select(Document.id).where(Document.id.in_(ids), Document.workspace_id == ctx.workspace.id,
                                  Document.path.is_not(None))
    ).all())
    existing = set(ctx.db.scalars(select(NotebookDocument.document_id).where(NotebookDocument.notebook_id == nb.id)))
    for doc_id in valid - existing:
        ctx.db.add(NotebookDocument(notebook_id=nb.id, document_id=doc_id))
    # Their ideas are read in the background now, so a map asked for later finds them ready.
    fresh = [d for d in ctx.db.scalars(select(Document).where(Document.id.in_(valid - existing))) if not ideas_fresh(d)]
    if fresh and settings.llm_api_key:
        create_job(ctx.db, ctx.workspace.id, "ideas", {"document_ids": [str(d.id) for d in fresh]}, max_attempts=2)
    if valid - existing:
        report_suggestions.queue_warmup(ctx.db, ctx.workspace.id)  # the Create report dialog's templates, ready before it is opened
    return len(valid - existing)


@router.post("")
def create_notebook(body: NotebookIn, ctx: Ctx = Depends(get_ctx)):
    nb = Notebook(workspace_id=ctx.workspace.id, title=_input_title(body.title), description=body.description)
    ctx.db.add(nb)
    ctx.db.flush()
    added = _add_docs(ctx, nb, body.document_ids)
    ctx.db.commit()
    return {"id": str(nb.id), "title": visible_notebook_title(nb.title), "added": added}


ARCHIVE_TITLE = "All posts"


def ensure_archive_notebook(ctx: Ctx) -> Notebook:
    """The workspace's "All posts" notebook, topped up with every indexed post (locked posts are skipped)."""
    def find() -> Notebook | None:
        return ctx.db.scalar(select(Notebook).where(Notebook.workspace_id == ctx.workspace.id,
                                                    Notebook.is_archive.is_(True)))

    nb = find()
    if not nb:
        try:
            nb = Notebook(workspace_id=ctx.workspace.id, title=ARCHIVE_TITLE, is_archive=True,
                          description="Every indexed post in your archive, kept up to date.")
            ctx.db.add(nb)
            ctx.db.flush()
        except IntegrityError:  # a concurrent request made it first (uq_notebooks_one_archive)
            ctx.db.rollback()
            nb = find()
    ids = list(ctx.db.scalars(select(Document.id).where(Document.workspace_id == ctx.workspace.id)))
    _add_docs(ctx, nb, ids)
    ctx.db.commit()
    return nb


@router.get("/landing")
def landing(ctx: Ctx = Depends(get_ctx)):
    """Where signing in opens, in one quick call: whether the workspace ever connected a source, and the notebook
    worked on last (the All posts notebook when there is no other)."""
    # One round trip (the database can be far away): the newest notebook, archive last, and whether a source exists.
    has_source = select(Source.id).where(Source.workspace_id == ctx.workspace.id).exists()
    row = ctx.db.execute(
        select(Notebook.id, has_source.label("onboarded"))
        .where(Notebook.workspace_id == ctx.workspace.id)
        .order_by(Notebook.is_archive.asc(), Notebook.updated_at.desc()).limit(1)
    ).first()
    latest = row[0] if row else None
    onboarded = bool(row[1]) if row else ctx.db.scalar(select(has_source)) or False
    if latest is None and onboarded:
        latest = archive_notebook(ctx)["id"]
    return {"onboarded": onboarded, "notebook_id": str(latest) if latest else None}


@router.post("/archive")
def archive_notebook(ctx: Ctx = Depends(get_ctx)):
    nb = ensure_archive_notebook(ctx)
    return {"id": str(nb.id), "title": visible_notebook_title(nb.title)}


@router.post("/from-topic/{topic_id}")
def notebook_from_topic(topic_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    topic = ctx.db.scalar(select(Topic).where(Topic.id == topic_id, Topic.workspace_id == ctx.workspace.id))
    if not topic:
        raise HTTPException(404, "Topic not found")
    ids = list(ctx.db.scalars(select(DocumentTopic.document_id).where(DocumentTopic.topic_id == topic.id)))
    nb = Notebook(workspace_id=ctx.workspace.id, title=_input_title(topic.name), description=topic.summary)
    ctx.db.add(nb)
    ctx.db.flush()
    added = _add_docs(ctx, nb, ids)
    ctx.db.commit()
    return {"id": str(nb.id), "title": visible_notebook_title(nb.title), "added": added}


@router.get("")
def list_notebooks(ctx: Ctx = Depends(get_ctx)):
    rows = ctx.db.scalars(
        select(Notebook).where(Notebook.workspace_id == ctx.workspace.id)
    ).all()
    ids = [n.id for n in rows]
    doc_counts = dict(ctx.db.execute(
        select(NotebookDocument.notebook_id, func.count()).where(NotebookDocument.notebook_id.in_(ids))
        .group_by(NotebookDocument.notebook_id)
    ).all()) if ids else {}
    chat_stats = {notebook_id: (count, latest) for notebook_id, count, latest in ctx.db.execute(
        select(Chat.notebook_id, func.count(), func.max(Chat.updated_at)).where(Chat.notebook_id.in_(ids))
        .group_by(Chat.notebook_id)
    ).all()} if ids else {}
    artifact_stats = {notebook_id: (count, latest) for notebook_id, count, latest in ctx.db.execute(
        select(Artifact.notebook_id, func.count(), func.max(Artifact.updated_at)).where(Artifact.notebook_id.in_(ids))
        .group_by(Artifact.notebook_id)
    ).all()} if ids else {}

    def epoch(value: datetime) -> float:
        return (value if value.tzinfo else value.replace(tzinfo=UTC)).timestamp()

    def activity_at(n: Notebook):
        """The latest notebook edit, chat activity, or generated-artifact activity."""
        candidates = [n.updated_at]
        candidates += [x[1] for x in (chat_stats.get(n.id), artifact_stats.get(n.id)) if x and x[1]]
        return max((x for x in candidates if x is not None), key=epoch)

    # Every notebook, including All posts, follows the same real activity order.
    rows.sort(key=lambda n: (epoch(activity_at(n)), epoch(n.created_at)), reverse=True)
    return [
        {"id": str(n.id), "title": visible_notebook_title(n.title), "description": n.description, "summary": n.summary,
         "document_count": doc_counts.get(n.id, 0), "chat_count": chat_stats.get(n.id, (0, None))[0],
         "artifact_count": artifact_stats.get(n.id, (0, None))[0], "is_archive": n.is_archive,
         "updated_at": activity_at(n).isoformat()}
        for n in rows
    ]


# Above /{notebook_id}, so "chats" is not read as a notebook id.
@router.get("/chats")
def list_all_chats(ctx: Ctx = Depends(get_ctx)):
    """Every chat in the workspace that has an answer, newest first (the video wizard's "Made from" menu)."""
    answered = select(Message.chat_id).where(Message.role == "assistant")
    rows = ctx.db.execute(
        select(Chat, Notebook.title).join(Notebook, Notebook.id == Chat.notebook_id)
        .where(Chat.workspace_id == ctx.workspace.id, Chat.id.in_(answered))
        .order_by(Chat.updated_at.desc())
    ).all()
    return [{"id": str(c.id), "title": c.title, "notebook_id": str(c.notebook_id),
             "notebook_title": visible_notebook_title(nb_title),
             "updated_at": c.updated_at.isoformat() if c.updated_at else None}
            for c, nb_title in rows]


@router.get("/{notebook_id}")
def get_notebook(notebook_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    nb = _get(ctx, notebook_id)
    if nb.is_archive:  # posts synced since it was made join on open
        ensure_archive_notebook(ctx)
    # The list's own columns only (not the posts' text and metadata), as the library does.
    rows = ctx.db.execute(
        select(*list_columns())
        .join(NotebookDocument, NotebookDocument.document_id == Document.id)
        .outerjoin(Source, Source.id == Document.source_id)
        .where(NotebookDocument.notebook_id == nb.id)
        # The notebook rail is an inbox: posts uploaded/imported most recently come first, regardless of the date
        # originally printed on the article.
        .order_by(Document.created_at.desc(), Document.published_at.desc().nulls_last())
    ).all()
    return {
        "id": str(nb.id),
        "title": visible_notebook_title(nb.title),
        "description": nb.description,
        "summary": nb.summary,
        "is_archive": nb.is_archive,
        "documents": serialize_list_rows(ctx.db, rows),
    }


@router.patch("/{notebook_id}")
def patch_notebook(notebook_id: uuid.UUID, body: NotebookPatch, ctx: Ctx = Depends(get_ctx)):
    nb = _get(ctx, notebook_id)
    if body.title is not None:
        nb.title = _input_title(body.title)
    if body.description is not None:
        nb.description = body.description
    ctx.db.commit()
    return {"id": str(nb.id), "title": visible_notebook_title(nb.title), "description": nb.description}


def _notebook_connector_out(row: OutboundMcpConnection, override: bool | None) -> dict:
    available = bool(row.enabled and row.status == "ready" and row.enabled_tools)
    return {
        "id": str(row.id),
        "name": row.name,
        "provider": row.provider,
        "account_label": row.account_label,
        "notebook_enabled": override is not False,
        "available": available,
        "tool_count": len(row.enabled_tools or []),
        "status": row.status,
        "auth_status": row.auth_status,
    }


@router.get("/{notebook_id}/connectors")
def list_notebook_connectors(notebook_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    """Connected external services and their effective switch for this notebook.

    This intentionally returns compact connection metadata instead of every tool schema; the notebook menu should be
    fast even when a service such as Notion exposes dozens of tools.
    """
    nb = _get(ctx, notebook_id)
    rows = ctx.db.execute(
        select(OutboundMcpConnection, NotebookMcpConnection.enabled)
        .outerjoin(
            NotebookMcpConnection,
            (NotebookMcpConnection.connection_id == OutboundMcpConnection.id)
            & (NotebookMcpConnection.notebook_id == nb.id),
        )
        .where(
            OutboundMcpConnection.workspace_id == ctx.workspace.id,
            OutboundMcpConnection.user_id == ctx.user.id,
            OutboundMcpConnection.deleted_at.is_(None),
        )
        .order_by(OutboundMcpConnection.created_at)
    ).all()
    return [_notebook_connector_out(row, override) for row, override in rows]


@router.patch("/{notebook_id}/connectors/{connection_id}")
def patch_notebook_connector(notebook_id: uuid.UUID, connection_id: uuid.UUID,
                             body: NotebookConnectorPatch, ctx: Ctx = Depends(get_ctx)):
    nb = _get(ctx, notebook_id)
    connection = ctx.db.scalar(select(OutboundMcpConnection).where(
        OutboundMcpConnection.id == connection_id,
        OutboundMcpConnection.workspace_id == ctx.workspace.id,
        OutboundMcpConnection.user_id == ctx.user.id,
        OutboundMcpConnection.deleted_at.is_(None),
    ))
    if not connection:
        raise HTTPException(404, "MCP connection not found")
    setting = ctx.db.get(NotebookMcpConnection, (nb.id, connection.id))
    if setting:
        setting.enabled = body.enabled
    else:
        setting = NotebookMcpConnection(notebook_id=nb.id, connection_id=connection.id, enabled=body.enabled)
        ctx.db.add(setting)
    ctx.db.commit()
    return _notebook_connector_out(connection, setting.enabled)


@router.delete("/{notebook_id}")
def delete_notebook(notebook_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    nb = _get(ctx, notebook_id)
    ctx.db.execute(delete(NotebookDocument).where(NotebookDocument.notebook_id == nb.id))
    ctx.db.delete(nb)
    ctx.db.commit()
    try:  # the notebook's chats go with it, and so does their memory
        storage.delete_prefix(f"ws/{ctx.workspace.id}/chats/{notebook_id}/")
    except Exception:
        log.warning("Could not remove chat memory files for notebook %s", notebook_id, exc_info=True)
    return {"ok": True}


@router.post("/{notebook_id}/documents")
def add_documents(notebook_id: uuid.UUID, body: DocumentsIn, ctx: Ctx = Depends(get_ctx)):
    nb = _get(ctx, notebook_id)
    added = _add_docs(ctx, nb, body.document_ids)
    ctx.db.commit()
    return {"added": added}


@router.delete("/{notebook_id}/documents/{document_id}")
def remove_document(notebook_id: uuid.UUID, document_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    nb = _get(ctx, notebook_id)
    ctx.db.execute(delete(NotebookDocument).where(NotebookDocument.notebook_id == nb.id,
                                                  NotebookDocument.document_id == document_id))
    ctx.db.commit()
    return {"ok": True}


def _fresh_videos(ctx: Ctx, rows: list[Artifact]) -> list[Artifact]:
    """Videos that may have changed on blog2video (generating, rendering, in an edit job, failed) are asked again, so
    the panel shows what blog2video says now. One whose first generation failed was refunded and removed: left out."""
    from app.services import blog2video as b2v
    from app.services import video_status

    maybe = [a for a in rows if a.type == "video" and (a.status in video_status.BUSY_STATUSES or a.status == "failed")]
    if not maybe or not b2v.configured():
        return rows
    vids = {r.artifact_id: r for r in ctx.db.scalars(select(B2VVideo).where(B2VVideo.artifact_id.in_([a.id for a in maybe])))}
    gone = video_status.refresh_busy(ctx.db, [(a, vids[a.id]) for a in maybe if a.id in vids], limit=5)
    return [a for a in rows if a.id not in gone]


@router.get("/{notebook_id}/artifacts")
def notebook_artifacts(notebook_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    nb = _get(ctx, notebook_id)
    rows = list(ctx.db.scalars(
        select(Artifact).where(Artifact.notebook_id == nb.id).order_by(Artifact.created_at.desc())
    ).all())
    rows = _fresh_videos(ctx, rows)
    jobs = latest_jobs(ctx.db, [a.id for a in rows])
    from app.services import artifact_feedback  # the ratings ride along on each artifact the panel lists

    return artifact_feedback.attach(ctx.db, ctx.user.id, [serialize_artifact(a, jobs.get(a.id)) for a in rows])


@router.get("/{notebook_id}/chats")
def list_chats(notebook_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    nb = _get(ctx, notebook_id)
    chats = ctx.db.scalars(select(Chat).where(Chat.notebook_id == nb.id).order_by(Chat.updated_at.desc())).all()
    return [{"id": str(c.id), "title": c.title, "updated_at": c.updated_at.isoformat() if c.updated_at else None}
            for c in chats]


def _get_chat(ctx: Ctx, chat_id: uuid.UUID) -> Chat:
    chat = ctx.db.scalar(select(Chat).where(Chat.id == chat_id, Chat.workspace_id == ctx.workspace.id))
    if not chat:
        raise HTTPException(404, "Chat not found")
    return chat


def _cite(marker: int, path: str, line_start: int, line_end: int, span: str, doc: Document | None) -> dict:
    """One citation as the API returns it. A post citation has a document; a chat citation does not, and its title
    names the earlier topic ("Earlier chat: Evals and benchmarks")."""
    if doc is not None:
        base = {"kind": "post", "document_id": str(doc.id), "title": doc.title, "url": doc.url}
    else:
        slug = path.rsplit("/", 1)[-1].removesuffix(".md").replace("-", " ").strip()
        base = {"kind": "chat", "document_id": None, "title": f"Earlier chat: {slug.capitalize()}", "url": ""}
    return {"marker": marker, **base, "path": path, "line_start": line_start, "line_end": line_end, "span": span}


@router.get("/chats/{chat_id}/messages")
def chat_messages(chat_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    chat = _get_chat(ctx, chat_id)
    msgs = ctx.db.scalars(select(Message).where(Message.chat_id == chat.id).order_by(Message.created_at)).all()
    doc_ids = {c.document_id for m in msgs for c in m.citations if c.document_id}
    docs = {d.id: d for d in ctx.db.scalars(select(Document).where(Document.id.in_(doc_ids)))} if doc_ids else {}
    fb = {f.message_id: f for f in ctx.db.scalars(
        select(MessageFeedback).where(MessageFeedback.message_id.in_([m.id for m in msgs])))} if msgs else {}
    out = []
    for m in msgs:
        cites = [_cite(c.marker, c.path, c.line_start, c.line_end, c.span or "", docs.get(c.document_id))
                 for c in sorted(m.citations, key=lambda c: c.marker)]
        out.append({"id": str(m.id), "role": m.role, "text": m.content, "citations": cites,
                    "feedback": _feedback_out(fb.get(m.id)), "topic": (m.recall_json or {}).get("topic") or "",
                    "external_sources": (m.recall_json or {}).get("external_sources") or [],
                    "external_widgets": [
                        widget for widget in ((m.recall_json or {}).get("external_widgets") or [])
                        if widget_is_displayable(widget.get("result") if isinstance(widget, dict) else None)
                    ],
                    "created_artifacts": (m.recall_json or {}).get("created_artifacts") or [],
                    "background_status": (m.recall_json or {}).get("background_status"),
                    "steps": _saved_step_messages(m.recall_json),
                    # A "create a quiz" answer: the dialog and settings it opened, so the chat can open them again.
                    "action": (m.recall_json or {}).get("action")})
    return out


FEEDBACK_REASONS = {"wrong", "missed", "forgot_chat", "mixed_chat", "bad_sources", "other"}


class FeedbackIn(BaseModel):
    rating: Literal["up", "down"] | None  # null takes the rating back
    reasons: list[str] = []
    comment: str | None = Field(None, max_length=1000)


def _feedback_out(f: MessageFeedback | None) -> dict | None:
    if not f:
        return None
    return {"rating": "up" if f.rating > 0 else "down", "reasons": f.reasons or [], "comment": f.comment}


@router.put("/messages/{message_id}/feedback")
def rate_message(message_id: uuid.UUID, body: FeedbackIn, ctx: Ctx = Depends(get_ctx)):
    """Thumbs up or down on an assistant answer. Saves the question, the answer, what it cited and how recall behaved
    next to the rating, so the ratings can be used to improve recall. Rating again replaces; null removes."""
    db = ctx.db
    msg = db.scalar(select(Message).join(Chat, Chat.id == Message.chat_id)
                    .where(Message.id == message_id, Chat.workspace_id == ctx.workspace.id))
    if not msg or msg.role != "assistant":
        raise HTTPException(404, "Answer not found")
    row = db.scalar(select(MessageFeedback).where(MessageFeedback.message_id == msg.id))
    if body.rating is None:
        if row:
            db.delete(row)
            db.commit()
        return {"feedback": None}
    chat = db.get(Chat, msg.chat_id)
    question = db.scalar(select(Message.content).where(Message.chat_id == msg.chat_id, Message.role == "user",
                                                       Message.created_at <= msg.created_at)
                         .order_by(Message.created_at.desc()).limit(1)) or ""
    sources = [{"kind": c.kind, "path": c.path, "line_start": c.line_start, "line_end": c.line_end}
               for c in sorted(msg.citations, key=lambda c: c.marker)]
    reasons = [r for r in dict.fromkeys(body.reasons) if r in FEEDBACK_REASONS] if body.rating == "down" else []
    if not row:
        row = MessageFeedback(workspace_id=ctx.workspace.id, message_id=msg.id)
        db.add(row)
    row.notebook_id, row.chat_id = chat.notebook_id, chat.id
    row.rating = 1 if body.rating == "up" else -1
    row.reasons = reasons
    row.comment = (body.comment or "").strip() or None
    row.question, row.answer, row.sources, row.recall = question, msg.content, sources, msg.recall_json or {}
    db.commit()
    note = ", ".join(reasons) + (f": {row.comment}" if row.comment and not settings.langfuse_mask_text else "")
    lf.score((msg.recall_json or {}).get("trace_id"), "user_feedback", float(row.rating), comment=note or None,
             score_id=f"{msg.id}-user_feedback")
    return {"feedback": _feedback_out(row)}


@router.get("/feedback/export")
def export_feedback(ctx: Ctx = Depends(get_ctx), rating: Literal["up", "down"] | None = None,
                    notebook_id: uuid.UUID | None = None, limit: int = 200):
    """The ratings with everything needed to study recall: question, answer, cited lines, reasons and the recall
    trace (triage route, the memory notes the agent saw, the steps it took). Newest first."""
    q = select(MessageFeedback).where(MessageFeedback.workspace_id == ctx.workspace.id)
    if rating:
        q = q.where(MessageFeedback.rating == (1 if rating == "up" else -1))
    if notebook_id:
        q = q.where(MessageFeedback.notebook_id == notebook_id)
    rows = ctx.db.scalars(q.order_by(MessageFeedback.updated_at.desc()).limit(min(limit, 1000))).all()
    return [{"id": str(f.id), "message_id": str(f.message_id) if f.message_id else None,
             "chat_id": str(f.chat_id) if f.chat_id else None,
             "notebook_id": str(f.notebook_id) if f.notebook_id else None,
             "rating": "up" if f.rating > 0 else "down", "reasons": f.reasons, "comment": f.comment,
             "question": f.question, "answer": f.answer, "sources": f.sources, "recall": f.recall,
             "rated_at": f.updated_at.isoformat() if f.updated_at else None} for f in rows]


@router.delete("/chats/{chat_id}")
def delete_chat(chat_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    chat = _get_chat(ctx, chat_id)
    workspace_id, notebook_id = chat.workspace_id, chat.notebook_id
    ctx.db.delete(chat)
    ctx.db.commit()
    try:
        forget_chat(workspace_id, notebook_id, chat_id, ctx.db)
    except Exception:  # the chat is gone either way; a leftover folder is removed by the cleanup pass
        log.warning("Could not remove chat memory files for %s", chat_id, exc_info=True)
        ctx.db.rollback()
    return {"ok": True}


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


CHAT_KEEPALIVE_SECONDS = 15.0
_detached_streams: set[asyncio.Task] = set()  # the loop only holds tasks weakly: these must not be collected mid-answer


def _detached(stream: AsyncIterator[str], keepalive: float = CHAT_KEEPALIVE_SECONDS,
              on_leave=None) -> AsyncIterator[str]:
    """Runs a stream on its own, so a phone that locks or loses signal stops only the reading: the answer is still
    researched and saved, for the app to find when it comes back. Long silences send an SSE comment, which clients
    ignore, so that nothing along the way takes the quiet connection for a dead one."""
    chunks: asyncio.Queue[str | None] = asyncio.Queue()

    async def pump() -> None:
        try:
            async for chunk in stream:
                chunks.put_nowait(chunk)
        finally:
            chunks.put_nowait(None)

    task = asyncio.create_task(pump())
    _detached_streams.add(task)
    task.add_done_callback(_detached_streams.discard)

    async def read() -> AsyncIterator[str]:
        finished = False
        try:
            while True:
                try:
                    chunk = await asyncio.wait_for(chunks.get(), timeout=keepalive)
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                if chunk is None:
                    finished = True
                    return
                yield chunk
        finally:
            if not finished and on_leave is not None:  # the client stopped reading before the stream ended
                on_leave()

    return read()


_STEP_LABEL = {
    "list": "Scanning the archive", "search": "Searching for", "read": "Reading", "think": "",
    "recall": "Remembering", "external": "", "external_connect": "Connecting to",
    "external_call": "Calling", "external_result": "Received data from", "external_error": "Call failed:",
}


def _step_message(kind: str, detail: str) -> str:
    return f"{_STEP_LABEL.get(kind, kind)} {detail}".strip()


def _saved_step_messages(recall: dict | None) -> list[str]:
    """Return the same human-readable steps after a saved chat is reopened."""
    data = recall or {}
    saved = data.get("steps") or []
    messages = [
        _step_message(str(step.get("kind") or ""), str(step.get("detail") or ""))
        for step in saved
        if isinstance(step, dict) and (step.get("kind") or step.get("detail"))
    ]
    # External connect/call/result events used to be streamed without being added to recall_json. Fill only those
    # missing events from the recorded sources, keeping every step that was saved at the time.
    sources = [source for source in (data.get("external_sources") or []) if isinstance(source, dict)]
    if not sources:
        return messages
    connected: set[str] = set()
    for source in sources:
        connection = str(source.get("connection") or "External tool")
        tool = str(source.get("tool") or "tool")
        if connection not in connected:
            connect = f"Connecting to {connection}"
            if connect not in messages:
                messages.append(connect)
            connected.add(connection)
        for message in (f"Calling {connection} / {tool}", f"Received data from {connection} / {tool}"):
            if message not in messages:
                messages.append(message)
    return messages


# Part of every answer cache key: raise it when retrieval changes, so answers from the old pipeline are not reused.
PIPELINE_VERSION = "2"


def answer_cache_key(notebook_id: uuid.UUID, question: str, docs: list[Document], profile: str) -> str:
    """Same notebook, same question (case, spacing and end punctuation aside), same post versions, same writer notes,
    same retrieval pipeline (PIPELINE_VERSION and whether the router is on)."""
    q = re.sub(r"\s+", " ", question.lower()).strip().rstrip("?!. ")
    posts = "\n".join(sorted(f"{d.path}\t{d.content_hash or ''}\t{d.updated_at.isoformat() if d.updated_at else ''}"
                             for d in docs))
    pipeline = f"{PIPELINE_VERSION}:{'router' if settings.chat_router else 'prefetch'}"
    return hashlib.sha256(f"{notebook_id}\n{q}\n{posts}\n{profile}\n{pipeline}".encode()).hexdigest()


def _cached_answer(db, key: str) -> tuple[Message, ResearchResult] | None:
    since = datetime.now(UTC) - timedelta(days=settings.chat_answer_cache_days)
    hit = db.scalar(select(Message).where(Message.cache_key == key, Message.role == "assistant",
                                          Message.created_at >= since)
                    .order_by(Message.created_at.desc()).limit(1))
    if hit is None or not hit.citations:
        return None
    if "topic" not in (hit.recall_json or {}):
        return None  # saved before answers carried a topic: answer afresh, so the next steps name what it is about
    cites = [VerifiedCitation(c.marker, c.path, c.line_start, c.line_end, c.span or "")
             for c in sorted(hit.citations, key=lambda c: c.marker)]
    recall = {k: v for k, v in (hit.recall_json or {}).items() if k not in {"steps", "timings_ms", "kind", "unsupported"}}
    return hit, ResearchResult(hit.content, False, cites, kind="archive", recall={**recall, "cache_hit": str(hit.id)},
                               topic=(hit.recall_json or {}).get("topic") or "")


def _last_answer(db, prior: list[Message]) -> LastAnswer | None:
    """The chat's latest assistant answer with its verified citations, for "make it shorter" style follow ups."""
    last = next((m for m in prior if m.role == "assistant"), None)  # prior is newest first
    if last is None or not last.citations:
        return None
    return LastAnswer(last.content, [VerifiedCitation(c.marker, c.path, c.line_start, c.line_end, c.span or "")
                                     for c in sorted(last.citations, key=lambda c: c.marker)])


def _pieces(text: str, size: int = 400) -> list[str]:
    """A cached answer is sent as a few deltas, so it arrives the way a streamed one does."""
    return [text[i:i + size] for i in range(0, len(text), size)]


async def _learn(db, workspace_id: uuid.UUID, message_id: uuid.UUID, kind: str,
                 trace: ChatTrace | None = None) -> list[dict]:
    """Queue the memory update for the writer's message, then wait briefly so the chat can say what was saved.
    The answer has already been sent; if the job is slow the notes still save, they just are not announced."""
    trace = trace or ChatTrace()
    if not settings.llm_api_key:
        trace.add("notes", "workspace notes: not updated (no LLM_API_KEY)")
        return []
    if kind in ("chitchat", "create"):
        trace.add("notes", f"workspace notes: not updated ({kind} never holds a lasting note)")
        return []
    job = create_job(db, workspace_id, "memory_update", {"message_id": str(message_id)}, max_attempts=2)
    started = time.monotonic()
    deadline = started + settings.memory_notice_wait_seconds
    while time.monotonic() < deadline:
        await asyncio.sleep(0.4)
        db.refresh(job)
        waited = f"{time.monotonic() - started:.1f}s"
        if job.status == "failed":
            trace.add("notes", f"workspace notes: the memory_update job failed after {waited}: {job.error}")
            return []
        if job.status == "done":
            saved = (job.result or {}).get("saved") or []
            trace.add("notes", f"workspace notes: the memory_update job finished after {waited}: "
                               + (", ".join(f"{c['op']} {c['key']}" for c in saved) if saved else "nothing saved")
                               + " (the worker's own log says why: logger 'app.pipeline.memory')")
            return saved
    trace.add("notes", f"workspace notes: the memory_update job (status {job.status}) was still running after "
                       f"{settings.memory_notice_wait_seconds:.0f}s, so nothing was announced; "
                       "it keeps running in the worker")
    return []


def _size_bucket(posts: int) -> str:
    return "0" if posts == 0 else "1-10" if posts <= 10 else "11-50" if posts <= 50 else "51-200" if posts <= 200 else "200+"


JUDGED_OUTCOMES = {"answered", "writer_uncovered", "refused_no_cites", "cites_dropped"}


def should_judge(outcome: str) -> bool:
    """A sample of archive answers (and of refusals, to catch false ones) is scored by the LLM judge in the worker."""
    return (outcome in JUDGED_OUTCOMES and lf.enabled() and bool(settings.llm_api_key)
            and random.random() < settings.chat_judge_sample_rate)


@router.post("/{notebook_id}/chat")
async def chat(notebook_id: uuid.UUID, body: ChatIn, ctx: Ctx = Depends(get_ctx), request: Request = None):
    annotate(request, is_new_chat=body.chat_id is None, is_retry=body.retry_message_id is not None,
             chat_id=str(body.chat_id) if body.chat_id else None, asked_from=(body.label or None))
    nb = _get(ctx, notebook_id)
    db = ctx.db
    # Administrators may configure a capped plan: refuse with a real 402 before the stream starts.
    plan = check_limit(db, ctx.workspace, "chat_messages")
    if plan.id == GUEST_PLAN.id:
        db.commit()  # check_limit took it from the device's allowance; the stream below has a transaction of its own
    trace = ChatTrace(notebook=nb.title, message=body.question)
    workspace_id = ctx.workspace.id

    async def _run():
        # Every database write of this message happens in here, in the stream. FastAPI closes the request's session
        # when this endpoint returns, which is before the stream runs, and closing rolls back anything not yet
        # committed: a chat row added out here would be gone by the time the question is saved.
        chat_row = db.get(Chat, body.chat_id) if body.chat_id else None
        if body.chat_id and (not chat_row or chat_row.notebook_id != nb.id):
            log.warning("Chat %s is not in notebook %s; starting a new chat", body.chat_id, nb.id)
        if not chat_row or chat_row.notebook_id != nb.id:
            label = (body.label or "").strip()
            title = f"{label}: {body.question}" if label else body.question
            chat_row = Chat(workspace_id=workspace_id, notebook_id=nb.id, title=title[:120])
            db.add(chat_row)
            db.flush()
        retrying = False
        if body.retry_message_id and chat_row.notebook_id == nb.id:
            # Only a chat's last answer can be retried; it and its question go, the question is asked again below.
            last_two = db.scalars(
                select(Message).where(Message.chat_id == chat_row.id).order_by(Message.created_at.desc()).limit(2)
            ).all()
            if (len(last_two) == 2 and last_two[0].id == body.retry_message_id and last_two[0].role == "assistant"
                    and last_two[1].role == "user"):
                body.question = last_two[1].content
                for old in last_two:
                    db.delete(old)
                db.flush()
                retrying = True
            else:
                log.warning("Retry of message %s refused: it is not the last answer of chat %s",
                            body.retry_message_id, chat_row.id)
        chat_row.updated_at = datetime.now(UTC)  # keeps the history list newest first
        trace.chat_id = str(chat_row.id)
        trace.start_langfuse(user=ctx.user.id, session=str(chat_row.id),
                             metadata={"notebook_id": str(nb.id), "retry": retrying})
        yield _sse("status", {"chat_id": str(chat_row.id), "message": "Preparing research"})
        # Memory: the chat so far (before this message), oldest first, capped to the last few turns.
        # Two stages, not one: the first query of the stream also waits for a database connection (the request's own
        # was given back before the stream started), so a slow "db-history" next to a fast "db-notes" means the time
        # went on connecting (network distance, a database waking up), not on the queries.
        with trace.stage("db-history"):
            prior = db.scalars(
                select(Message).where(Message.chat_id == chat_row.id).order_by(Message.created_at.desc()).limit(8)
            ).all()
            history = [Turn(m.role, m.content, (m.recall_json or {}).get("background_status"))
                       for m in reversed(prior)]
        with trace.stage("db-notes"):
            facts = list_facts(db, ctx.workspace.id)
            profile = profile_text(facts)
        # Chat memory (topic summaries and exact quotes from earlier in this notebook's chats), loaded here so the
        # research thread needs no database session. None when the feature is off or nothing is remembered yet.
        with trace.stage("chat-memory(R2)"):
            chat_memory = load_chat_memory(db, ctx.workspace.id, nb.id, chat_row.id, {str(m.id) for m in prior})
        with trace.stage("load-posts"):
            # Only the columns the chat uses: the full rows carry each post's text and metadata (about 1 MB for 130
            # posts), which made this the slowest query of the message.
            docs = db.scalars(
                select(Document)
                .join(NotebookDocument, NotebookDocument.document_id == Document.id)
                .where(NotebookDocument.notebook_id == nb.id, Document.path.is_not(None))
                .options(load_only(Document.id, Document.path, Document.title, Document.url, Document.content_hash,
                                   Document.updated_at))
            ).all()
        allowed = {d.path: d.title for d in docs}
        by_path = {d.path: d for d in docs}
        trace.tag(f"posts:{_size_bucket(len(docs))}")
        corpus = Corpus(ctx.workspace.id)
        last_answer = _last_answer(db, prior)
        external_bundle = load_external_tools(ctx.workspace.id, ctx.user.id, db, notebook_id=nb.id)
        # A message that refers back to the conversation ("explain how to use it") is never a cached repeat.
        cache_key = (answer_cache_key(nb.id, body.question, docs, profile)
                     if settings.chat_answer_cache_days > 0 and docs and not external_bundle.tools
                     and not refers_back(body.question)
                     else None)
        lookup_key = None if retrying else cache_key  # a retry researches again: it never takes a cached answer
        user_msg = Message(chat_id=chat_row.id, role="user", content=body.question)
        db.add(user_msg)
        if not retrying:  # a retry replaces a message that was already counted
            record_chat_message(db, workspace_id)  # saved with the question by the commit below
        trace.add("load",
                  f"history: {len(prior)} message(s) of this chat  [Postgres]",
                  f"workspace notes: {len(facts)} note(s)  [Postgres]",
                  ("chat memory: OFF (CHAT_MEMORY_READ=false), nothing read from R2" if not settings.chat_memory_read
                   else "chat memory: nothing remembered for this chat yet, or it failed to load" if chat_memory is None
                   else f"chat memory: {len(chat_memory.tf.entries)} topic(s) of this chat, "
                        f"{len(chat_memory.topics)} topic file(s) read  "
                        "[R2 manifest check, files from the local disk cache]"),
                  "your message is saved to Postgres while research starts")

        loop = asyncio.get_running_loop()
        steps: asyncio.Queue = asyncio.Queue()
        observed_steps: list[tuple[str, str]] = []

        def on_step(kind: str, detail: str) -> None:
            observed_steps.append((kind, detail))
            loop.call_soon_threadsafe(steps.put_nowait, (kind, detail))

        external_bundle.on_step = on_step

        def on_delta(text: str | None) -> None:
            loop.call_soon_threadsafe(steps.put_nowait, ("delta", text) if text is not None else ("reset", ""))

        cached = _cached_answer(db, lookup_key) if lookup_key else None
        if cached is not None:
            hit, result = cached
            with trace.stage("save-question"):
                db.commit()
            trace.add("route", f"CACHE: the same question was answered in this notebook on "
                               f"{hit.created_at:%Y-%m-%d %H:%M} with the same posts and notes, so that answer "
                               "(message " + str(hit.id)[:8] + ") is reused: no triage, no model call")
            trace.mark("first-delta")
            for piece in _pieces(result.text):
                yield _sse("delta", {"text": piece})
        else:
            use_trace(trace)  # asyncio.to_thread copies this context, so research() finds the trace
            task = asyncio.create_task(asyncio.to_thread(
                research, corpus, allowed, body.question, on_step, history, nb.title, profile,
                on_delta=on_delta, last_answer=last_answer,
                external_tools=external_bundle.tools,
                external_sources=external_bundle.sources,
                external_widgets=external_bundle.widgets,
                external_aliases=external_bundle.aliases,
                external_destinations=[destination.as_dict() for destination in external_bundle.destinations],
                workspace_id=ctx.workspace.id,
                notebook_id=nb.id,
                fresh=retrying,
                **({"chat_memory": chat_memory} if chat_memory is not None else {})))
            await asyncio.sleep(0)  # let the research thread start before the commit below holds this loop
            with trace.stage("save-question(while research runs)"):
                db.commit()
            while not task.done() or not steps.empty():
                try:
                    kind, detail = await asyncio.wait_for(steps.get(), timeout=0.25)
                except TimeoutError:
                    continue
                if kind == "delta":
                    if "first-delta" not in trace.marks:
                        trace.mark("first-delta")
                    yield _sse("delta", {"text": detail})
                elif kind == "reset":
                    yield _sse("reset", {})
                else:
                    yield _sse("step", {"kind": kind, "message": _step_message(kind, detail)})
            try:
                result = task.result()
            except Exception as exc:
                log.exception("Research failed for chat %s: %r", chat_row.id, body.question[:200])  # cause, not just "lost signal"
                timed_out = "timeout" in type(exc).__name__.lower()
                trace.error = ("a model request timed out" if timed_out
                               else "research raised (see the traceback above)") + "; no answer was saved"
                trace.set_outcome("timeout" if timed_out else "exception")
                yield _sse("error", {"message": "That took too long to answer. Try again in a moment." if timed_out
                                     else "Something went wrong while researching. Try again."})
                return

        end_save = trace.begin("save-answer")
        outcome = "cache_hit" if cached is not None else outcome_of(result)
        trace.set_outcome(outcome)
        trace.tag(f"kind:{result.kind}", f"path:{'cache' if cached is not None else (result.recall or {}).get('path') or result.kind}")
        if result.kind == "archive" and cached is None and not ((result.recall or {}).get("prefetch") or {}).get("passages"):
            trace.tag("retrieval_empty")
        trace.output = result.text
        cacheable = result.kind == "archive" and not result.unsupported and bool(result.citations)
        initial_background = ({
            "state": "working",
            "message": "Creating the NoteStack artifact in the background",
        } if result.background_action else None)
        msg = Message(chat_id=chat_row.id, role="assistant", content=result.text,
                      cache_key=cache_key if cacheable else None,
                      recall_json={**result.recall, "kind": result.kind, "unsupported": result.unsupported,
                                   "topic": result.topic, "outcome": outcome,
                                   **({"trace_id": trace.trace_id} if trace.trace_id else {}),
                                   "external_sources": result.external_sources,
                                   "external_widgets": result.external_widgets,
                                   "created_artifacts": result.created_artifacts,
                                   "background_status": initial_background,
                                   "steps": [{"kind": k, "detail": d}
                                             for k, d in (observed_steps or result.steps)],
                                   "timings_ms": {name: round(took) for name, took in trace.stages},
                                   **({"first_delta_ms": round(trace.marks["first-delta"])}
                                      if "first-delta" in trace.marks else {})})
        db.add(msg)
        db.flush()
        citations = []
        for c in result.citations:
            if is_chat_path(c.path):  # verified against the notebook's chat memory by research()
                db.add(Citation(message_id=msg.id, kind="chat", document_id=None, marker=c.marker, path=c.path,
                                line_start=c.line_start, line_end=c.line_end, span=c.quote))
                citations.append(_cite(c.marker, c.path, c.line_start, c.line_end, c.quote, None))
                continue
            doc = by_path.get(c.path)
            if not doc:
                continue
            db.add(Citation(message_id=msg.id, document_id=doc.id, marker=c.marker, path=c.path,
                            line_start=c.line_start, line_end=c.line_end, span=c.quote))
            citations.append(_cite(c.marker, c.path, c.line_start, c.line_end, c.quote, doc))
        db.commit()
        trace.add("save", f"assistant message saved to Postgres with {len(citations)} citation row(s) and recall_json "
                          "(triage choices, memory notes shown, steps, timings)")
        if result.background_action:
            background_job = create_job(
                db,
                ctx.workspace.id,
                "compound_action",
                {
                    **result.background_action,
                    "message_id": str(msg.id),
                    "notebook_id": str(nb.id),
                    "user_id": str(ctx.user.id),
                },
                max_attempts=2,
            )
            msg.recall_json = {
                **(msg.recall_json or {}),
                "background_status": {
                    **(initial_background or {}),
                    "job_id": str(background_job.id),
                },
            }
            db.commit()
            trace.add("save", "background compound action queued: it will run after the artifact is ready")
        if result.kind in ("chitchat", "create") or result.background_action:
            trace.add("save", f"chat-memory filing job: not queued ({result.kind} is not filed)")
        else:
            try:
                queued = queue_chat_memory(db, ctx.workspace.id, chat_row.id)
                trace.add("save", "chat-memory filing job: " + (
                    f"queued, the worker runs it about {settings.chat_memory_delay_seconds:.0f}s from now and then "
                    "writes the topic files to R2" if queued
                    else "not queued (one is already waiting, or filing is off)"))
            except Exception:  # memory is a bonus: a failed enqueue never costs the writer their answer
                log.warning("Could not queue chat memory", exc_info=True)
                db.rollback()
                trace.add("save", "chat-memory filing job: could not be queued (see the warning above)")
        if cached is None and should_judge(outcome):
            try:
                create_job(db, ctx.workspace.id, "chat_judge", {"message_id": str(msg.id)}, max_attempts=1)
                trace.add("save", "judge job queued: relevance, faithfulness or false refusal goes to Langfuse")
            except Exception:  # scoring is a bonus: never cost the writer their answer
                log.warning("Could not queue the chat judge", exc_info=True)
                db.rollback()
        if result.prompt_tokens or result.completion_tokens:
            record_usage(
                db,
                workspace_id=ctx.workspace.id,
                kind="llm",
                provider=provider_name(),
                model=settings.llm_model,
                quantity=result.prompt_tokens + result.completion_tokens,
                unit="tokens",
            )
        end_save()
        trace.mark("answer")
        answer_sent["yes"] = True  # set first: from here on a failure must never replace the answer on screen
        yield _sse("answer", {
            "message_id": str(msg.id),
            "text": result.text,
            "unsupported": result.unsupported,
            "citations": citations,
            "topic": result.topic,  # what the answer is about, for the next-step suggestions
            "action": result.action,  # a create request: the dialog to open, with its settings
            "external_sources": result.external_sources,
            "external_widgets": result.external_widgets,
            "created_artifacts": result.created_artifacts,
            "background_status": (msg.recall_json or {}).get("background_status"),
            # How many questions the plan has left ({used, limit, left}), or None when chat is unlimited.
            "quota": chat_quota(db, ctx.workspace) if plan.chat_messages >= 0 else None,
        })
        end_wait = trace.begin("notes-wait(after answer)")
        saved = await _learn(db, ctx.workspace.id, user_msg.id, result.kind, trace)
        end_wait()
        if saved:
            yield _sse("memory", {"saved": saved})
        yield _sse("done", {})

    answer_sent = {"yes": False}

    async def stream():
        try:
            async for chunk in _run():
                yield chunk
        except Exception:  # never leave the writer waiting on a stream that died without a word
            log.exception("Chat failed for notebook %s: %r", nb.id, body.question[:200])
            trace.error = trace.error or "the chat stream raised (see the traceback above)"
            db.rollback()
            if answer_sent["yes"]:  # the answer is saved and shown: only the after-answer extras failed
                trace.tag("error_after_answer")
                yield _sse("done", {})
            else:
                if not trace.outcome:
                    trace.set_outcome("exception")
                yield _sse("error", {"message": "Something went wrong while researching. Try again."})
        finally:
            trace.emit()  # one block per message, also when the client left or research failed
            db.commit()  # gives the connection back: this outlives the request, whose cleanup ran before the stream began

    # X-Accel-Buffering: nginx would otherwise hold the streamed answer back until the response ends.
    return StreamingResponse(_detached(stream(), on_leave=lambda: trace.tag("client_left")),
                             media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
