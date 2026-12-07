import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS prototypes (
    id            TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    source_kind   TEXT NOT NULL CHECK (source_kind IN ('github', 'local')),
    source_url    TEXT,
    commit_sha    TEXT,
    manifest_json TEXT NOT NULL,
    extracted_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    id           INTEGER PRIMARY KEY,
    prototype_id TEXT NOT NULL REFERENCES prototypes(id) ON DELETE CASCADE,
    kind         TEXT NOT NULL,
    path         TEXT NOT NULL,
    content      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS diagrams (
    id           INTEGER PRIMARY KEY,
    prototype_id TEXT NOT NULL REFERENCES prototypes(id) ON DELETE CASCADE,
    title        TEXT,
    source_path  TEXT NOT NULL,
    mermaid      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS visitors (
    id         TEXT PRIMARY KEY,
    consent    INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memory (
    visitor_id TEXT PRIMARY KEY REFERENCES visitors(id) ON DELETE CASCADE,
    summary    TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Events intentionally have no foreign key to prototypes: re-ingesting a
-- prototype must not wipe its analytics. Deleting a visitor removes their events.
CREATE TABLE IF NOT EXISTS events (
    id           INTEGER PRIMARY KEY,
    visitor_id   TEXT REFERENCES visitors(id) ON DELETE CASCADE,
    prototype_id TEXT NOT NULL,
    type         TEXT NOT NULL,
    step_id      TEXT,
    payload_json TEXT NOT NULL,
    created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_prototype ON events(prototype_id, created_at);
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
