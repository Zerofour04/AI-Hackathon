"""POST /api/chat: the visitor's question in, the agent's answer as Server-Sent Events out."""

import hashlib
import hmac
import json
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import StreamingResponse

from .. import store
from ..chat import Agent, CatalogEntry, CommandGuard, TextDelta, load_agent
from ..db import Connection
from ..models import ChatRequest
from .deps import ConnDep, SettingsDep
from .submissions import client_ip

router = APIRouter(tags=["chat"])
log = logging.getLogger(__name__)


def get_agent(request: Request, spec: str) -> Agent:
    # Tests put an agent on app.state; otherwise the AGENT setting decides.
    return getattr(request.app.state, "agent", None) or load_agent(spec)


@router.post(
    "/chat",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
def chat(body: ChatRequest, request: Request, conn: ConnDep, settings: SettingsDep):
    """Ask the agent, about the open project or the whole showroom. Server-Sent Events:

    `event: text` `{"delta": "..."}`, `event: action` with a frontend command such as
    `{"type": "startTour", "id": "invoice-ai", "stepId": "costs"}`, then `event: done` or
    `event: error`. Commands with unknown project, topic, step, anchor or diagram ids are dropped.
    """
    bundle = None
    if body.prototype_id:
        bundle = store.get_context(conn, body.prototype_id)
        if not bundle:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "prototype not found")
    _check_rate(conn, client_ip(request, settings.trust_proxy_headers), settings)
    manifests = {m.id: m for m in store.list_manifests(conn)}
    catalog = [
        CatalogEntry(id=m.id, name=m.name, one_liner=m.one_liner, topic=m.topic)
        for m in manifests.values()
    ]
    guard = CommandGuard(catalog, manifests, store.diagram_counts(conn), body.prototype_id)
    memory = store.get_memory(conn, body.visitor_id) if body.visitor_id else None
    agent = get_agent(request, settings.agent)
    # All database work is done here: the stream below must not use the connection.
    stream = _stream(agent(body.messages, catalog, bundle, body.demo_state, memory), guard)
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _stream(events: AsyncIterator, guard: CommandGuard) -> AsyncIterator[str]:
    try:
        async for event in events:
            if isinstance(event, TextDelta):
                yield _sse("text", {"delta": event.delta})
                continue
            command = guard.check(event)
            if command:
                yield _sse("action", command)
            else:
                log.warning("dropped command with unknown ids: %s", event)
        yield _sse("done", {})
    except Exception:
        log.exception("agent failed")
        yield _sse("error", {"message": "the agent failed; please try again"})


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _check_rate(conn: Connection, ip: str, settings) -> None:
    """Every answer may cost LLM money: limit requests per IP and in total per hour."""
    secret = settings.admin_token or "showroom"
    ip_hash = hmac.new(secret.encode(), ip.encode(), hashlib.sha256).hexdigest()
    now = datetime.now(UTC)
    since = (now - timedelta(hours=1)).isoformat()
    with conn.transaction(lock="chat:rate-limit"):
        mine = conn.execute(
            "SELECT COUNT(*) AS n FROM chat_requests WHERE ip_hash = ? AND created_at > ?",
            (ip_hash, since),
        ).fetchone()["n"]
        total = conn.execute(
            "SELECT COUNT(*) AS n FROM chat_requests WHERE created_at > ?", (since,)
        ).fetchone()["n"]
        if mine >= settings.chat_per_hour or total >= settings.chat_per_hour_total:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "too many questions; please try again later"
            )
        conn.execute("DELETE FROM chat_requests WHERE created_at < ?", (since,))
        conn.execute(
            "INSERT INTO chat_requests (ip_hash, created_at) VALUES (?, ?)",
            (ip_hash, now.isoformat()),
        )
