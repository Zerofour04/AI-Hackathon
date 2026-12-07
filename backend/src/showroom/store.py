"""Read and write showroom data in SQLite."""

import json
import uuid
from datetime import UTC, datetime

from .db import Connection
from .manifest.schema import Manifest
from .models import (
    AgentCommand,
    AssetFile,
    ContextBundle,
    CreateDemo,
    CreateEvent,
    Demo,
    Diagram,
    Document,
    Memory,
    Project,
    PrototypeSummary,
    Source,
    Visitor,
)


def _now() -> datetime:
    return datetime.now(UTC)


# --- Prototypes -------------------------------------------------------------


def save_prototype(
    conn: Connection,
    manifest: Manifest,
    documents: list[Document],
    diagrams: list[Diagram],
    assets: list[AssetFile],
    source: Source,
    publisher_submission_id: str | None = None,
) -> None:
    """Insert or fully replace a prototype with its documents, diagrams and assets."""
    m = manifest
    with conn.transaction():
        conn.execute("DELETE FROM prototypes WHERE id = ?", (m.id,))
        conn.execute(
            "INSERT INTO prototypes (id, name, source_kind, source_url, commit_sha,"
            " manifest_json, extracted_at, publisher_submission_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                m.id,
                m.name,
                source.kind,
                source.url,
                source.commit_sha,
                m.model_dump_json(),
                source.extracted_at.isoformat(),
                publisher_submission_id,
            ),
        )
        conn.executemany(
            "INSERT INTO documents (prototype_id, kind, path, content) VALUES (?, ?, ?, ?)",
            [(m.id, d.kind, d.path, d.content) for d in documents],
        )
        conn.executemany(
            "INSERT INTO diagrams (prototype_id, title, source_path, mermaid) VALUES (?, ?, ?, ?)",
            [(m.id, d.title, d.source_path, d.mermaid) for d in diagrams],
        )
        conn.executemany(
            "INSERT INTO assets (prototype_id, path, media_type, content) VALUES (?, ?, ?, ?)",
            [(m.id, a.path, a.media_type, a.content) for a in assets],
        )


def delete_prototype(conn: Connection, prototype_id: str) -> bool:
    with conn.transaction():
        conn.execute("DELETE FROM demos WHERE prototype_id = ?", (prototype_id,))
        return conn.execute("DELETE FROM prototypes WHERE id = ?", (prototype_id,)).rowcount > 0


def get_asset(conn: Connection, prototype_id: str, path: str) -> tuple[str, bytes] | None:
    """Return (media type, content) of a captured screenshot."""
    row = conn.execute(
        "SELECT media_type, content FROM assets WHERE prototype_id = ? AND path = ?",
        (prototype_id, path),
    ).fetchone()
    return (row["media_type"], bytes(row["content"])) if row else None


def list_prototypes(conn: Connection) -> list[PrototypeSummary]:
    rows = conn.execute("SELECT * FROM prototypes ORDER BY name").fetchall()
    return [_summary(row) for row in rows]


def get_source(conn: Connection, prototype_id: str) -> Source | None:
    row = conn.execute("SELECT * FROM prototypes WHERE id = ?", (prototype_id,)).fetchone()
    return _source(row) if row else None


def get_manifest(conn: Connection, prototype_id: str) -> Manifest | None:
    row = conn.execute(
        "SELECT manifest_json FROM prototypes WHERE id = ?", (prototype_id,)
    ).fetchone()
    return Manifest.model_validate_json(row["manifest_json"]) if row else None


def get_context(conn: Connection, prototype_id: str) -> ContextBundle | None:
    row = conn.execute("SELECT * FROM prototypes WHERE id = ?", (prototype_id,)).fetchone()
    if not row:
        return None
    documents = conn.execute(
        "SELECT kind, path, content FROM documents WHERE prototype_id = ? ORDER BY id",
        (prototype_id,),
    ).fetchall()
    diagrams = conn.execute(
        "SELECT title, source_path, mermaid FROM diagrams WHERE prototype_id = ? ORDER BY id",
        (prototype_id,),
    ).fetchall()
    return ContextBundle(
        manifest=Manifest.model_validate_json(row["manifest_json"]),
        documents=[Document(**dict(d)) for d in documents],
        diagrams=[Diagram(**dict(d)) for d in diagrams],
        demos=list_demos(conn, prototype_id),
        source=_source(row),
    )


def _source(row: dict) -> Source:
    return Source(
        kind=row["source_kind"],
        url=row["source_url"],
        commit_sha=row["commit_sha"],
        extracted_at=datetime.fromisoformat(row["extracted_at"]),
    )


def _summary(row: dict) -> PrototypeSummary:
    manifest = Manifest.model_validate_json(row["manifest_json"])
    return PrototypeSummary(
        id=manifest.id,
        name=manifest.name,
        one_liner=manifest.one_liner,
        status=manifest.status,
        mode=manifest.demo.mode,
        team=manifest.team.name,
        source=_source(row),
    )


# --- Visitors and memory ----------------------------------------------------


def create_visitor(conn: Connection) -> Visitor:
    visitor = Visitor(id=str(uuid.uuid4()), created_at=_now())
    conn.execute(
        "INSERT INTO visitors (id, consent, created_at) VALUES (?, 1, ?)",
        (visitor.id, visitor.created_at.isoformat()),
    )
    return visitor


def visitor_exists(conn: Connection, visitor_id: str) -> bool:
    return conn.execute("SELECT 1 FROM visitors WHERE id = ?", (visitor_id,)).fetchone() is not None


def delete_visitor(conn: Connection, visitor_id: str) -> bool:
    """Delete a visitor with their memory and events (cascade)."""
    return conn.execute("DELETE FROM visitors WHERE id = ?", (visitor_id,)).rowcount > 0


def get_memory(conn: Connection, visitor_id: str) -> Memory:
    row = conn.execute(
        "SELECT summary, updated_at FROM memory WHERE visitor_id = ?", (visitor_id,)
    ).fetchone()
    if not row:
        return Memory(summary="")
    return Memory(summary=row["summary"], updated_at=datetime.fromisoformat(row["updated_at"]))


def set_memory(conn: Connection, visitor_id: str, summary: str) -> Memory:
    memory = Memory(summary=summary, updated_at=_now())
    conn.execute(
        "INSERT INTO memory (visitor_id, summary, updated_at) VALUES (?, ?, ?)"
        " ON CONFLICT(visitor_id) DO UPDATE SET summary = excluded.summary,"
        " updated_at = excluded.updated_at",
        (visitor_id, memory.summary, memory.updated_at.isoformat()),
    )
    return memory


# --- Events -----------------------------------------------------------------


def add_event(conn: Connection, event: CreateEvent) -> None:
    conn.execute(
        "INSERT INTO events"
        " (visitor_id, prototype_id, type, step_id, payload_json, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (
            event.visitor_id,
            event.prototype_id,
            event.type,
            event.step_id,
            json.dumps(event.payload),
            _now().isoformat(),
        ),
    )


# --- Demos --------------------------------------------------------------------

DEMO_COLUMNS = (
    "id, prototype_id, kind, title, description, url, media_type, step_id, position, created_at,"
    " content IS NOT NULL AS has_file"
)


def list_demos(conn: Connection, prototype_id: str) -> list[Demo]:
    rows = conn.execute(
        f"SELECT {DEMO_COLUMNS} FROM demos WHERE prototype_id = ? ORDER BY position, id",
        (prototype_id,),
    ).fetchall()
    return [_demo(row) for row in rows]


def count_demos(conn: Connection, prototype_id: str) -> int:
    return conn.execute(
        "SELECT COUNT(*) AS n FROM demos WHERE prototype_id = ?", (prototype_id,)
    ).fetchone()["n"]


def add_demo(
    conn: Connection,
    prototype_id: str,
    demo: CreateDemo | dict,
    *,
    file: AssetFile | None = None,
) -> Demo:
    data = demo.model_dump() if isinstance(demo, CreateDemo) else demo
    with conn.transaction(lock=f"demos:{prototype_id}"):
        position = conn.execute(
            "SELECT COALESCE(MAX(position), -1) + 1 AS p FROM demos WHERE prototype_id = ?",
            (prototype_id,),
        ).fetchone()["p"]
        conn.execute(
            "INSERT INTO demos (prototype_id, kind, title, description, url, media_type,"
            " content, step_id, position, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                prototype_id,
                data["kind"],
                data["title"],
                data.get("description"),
                data.get("url"),
                file.media_type if file else None,
                file.content if file else None,
                data.get("step_id"),
                position,
                _now().isoformat(),
            ),
        )
        row = conn.execute(
            f"SELECT {DEMO_COLUMNS} FROM demos WHERE prototype_id = ? AND position = ?",
            (prototype_id, position),
        ).fetchone()
    return _demo(row)


def delete_demo(conn: Connection, prototype_id: str, demo_id: int) -> bool:
    return (
        conn.execute(
            "DELETE FROM demos WHERE id = ? AND prototype_id = ?", (demo_id, prototype_id)
        ).rowcount
        > 0
    )


def get_demo_file(conn: Connection, demo_id: int) -> tuple[str, bytes] | None:
    row = conn.execute(
        "SELECT media_type, content FROM demos WHERE id = ? AND content IS NOT NULL", (demo_id,)
    ).fetchone()
    return (row["media_type"], bytes(row["content"])) if row else None


def _demo(row: dict) -> Demo:
    created_at = row["created_at"]
    return Demo(
        id=row["id"],
        prototype_id=row["prototype_id"],
        kind=row["kind"],
        title=row["title"],
        description=row["description"],
        url=row["url"],
        file_url=f"/api/demos/{row['id']}/file" if row["has_file"] else None,
        media_type=row["media_type"],
        step_id=row["step_id"],
        position=row["position"],
        created_at=datetime.fromisoformat(created_at),
    )


# --- Projects -----------------------------------------------------------------


def list_projects(conn: Connection, topic: str | None = None) -> list[Project]:
    rows = conn.execute("SELECT manifest_json FROM prototypes ORDER BY name").fetchall()
    projects = [
        Project.from_manifest(Manifest.model_validate_json(r["manifest_json"])) for r in rows
    ]
    if topic:
        projects = [p for p in projects if (p.topic or "").casefold() == topic.casefold()]
    return projects


def list_topics(conn: Connection) -> list[str]:
    topics = {p.topic for p in list_projects(conn) if p.topic}
    return sorted(topics, key=str.casefold)


# --- Agent commands -----------------------------------------------------------


def add_command(conn: Connection, session_id: str, type_: str, payload: dict) -> AgentCommand:
    created_at = _now()
    with conn.transaction(lock=f"commands:{session_id}"):
        conn.execute(
            "INSERT INTO agent_commands (session_id, type, payload_json, created_at)"
            " VALUES (?, ?, ?, ?)",
            (session_id, type_, json.dumps(payload), created_at.isoformat()),
        )
        row = conn.execute(
            "SELECT MAX(id) AS id FROM agent_commands WHERE session_id = ?", (session_id,)
        ).fetchone()
    return AgentCommand(
        id=row["id"], session_id=session_id, type=type_, payload=payload, created_at=created_at
    )


def list_commands(
    conn: Connection, session_id: str, after: int = 0, limit: int = 50
) -> list[AgentCommand]:
    rows = conn.execute(
        "SELECT * FROM agent_commands WHERE session_id = ? AND id > ? ORDER BY id LIMIT ?",
        (session_id, after, limit),
    ).fetchall()
    return [
        AgentCommand(
            id=r["id"],
            session_id=r["session_id"],
            type=r["type"],
            payload=json.loads(r["payload_json"]),
            created_at=datetime.fromisoformat(r["created_at"]),
        )
        for r in rows
    ]
