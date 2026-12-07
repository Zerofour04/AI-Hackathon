"""Read and write showroom data in SQLite."""

import json
import mimetypes
import uuid
from datetime import UTC, datetime

from .db import Connection
from .ingestion.extract import ExtractedPrototype
from .manifest.schema import Manifest
from .models import (
    ContextBundle,
    CreateEvent,
    Diagram,
    Document,
    Memory,
    PrototypeSummary,
    Source,
    Visitor,
)


def _now() -> datetime:
    return datetime.now(UTC)


# --- Prototypes -------------------------------------------------------------


def save_prototype(conn: Connection, extracted: ExtractedPrototype, source: Source) -> None:
    """Insert or fully replace a prototype with its documents, diagrams and assets."""
    m = extracted.manifest
    assets = [
        (m.id, relative, _media_type(relative), source_file.read_bytes())
        for relative, source_file in extracted.assets
    ]
    with conn.transaction():
        conn.execute("DELETE FROM prototypes WHERE id = ?", (m.id,))
        conn.execute(
            "INSERT INTO prototypes"
            " (id, name, source_kind, source_url, commit_sha, manifest_json, extracted_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                m.id,
                m.name,
                source.kind,
                source.url,
                source.commit_sha,
                m.model_dump_json(),
                source.extracted_at.isoformat(),
            ),
        )
        conn.executemany(
            "INSERT INTO documents (prototype_id, kind, path, content) VALUES (?, ?, ?, ?)",
            [(m.id, d.kind, d.path, d.content) for d in extracted.documents],
        )
        conn.executemany(
            "INSERT INTO diagrams (prototype_id, title, source_path, mermaid) VALUES (?, ?, ?, ?)",
            [(m.id, d.title, d.source_path, d.mermaid) for d in extracted.diagrams],
        )
        conn.executemany(
            "INSERT INTO assets (prototype_id, path, media_type, content) VALUES (?, ?, ?, ?)",
            assets,
        )


def delete_prototype(conn: Connection, prototype_id: str) -> bool:
    return conn.execute("DELETE FROM prototypes WHERE id = ?", (prototype_id,)).rowcount > 0


def get_asset(conn: Connection, prototype_id: str, path: str) -> tuple[str, bytes] | None:
    """Return (media type, content) of a captured screenshot."""
    row = conn.execute(
        "SELECT media_type, content FROM assets WHERE prototype_id = ? AND path = ?",
        (prototype_id, path),
    ).fetchone()
    return (row["media_type"], bytes(row["content"])) if row else None


def _media_type(path: str) -> str:
    return mimetypes.guess_type(path)[0] or "application/octet-stream"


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
