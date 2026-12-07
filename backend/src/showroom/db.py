"""Database access for SQLite (local development, tests) and Postgres (production).

Code uses `?` placeholders and the small `Connection` API below; the Postgres
adapter translates placeholders. Set DATABASE_URL to use Postgres.
"""

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS prototypes (
    id            TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    source_kind   TEXT NOT NULL CHECK (source_kind IN ('github', 'local')),
    source_url    TEXT,
    commit_sha    TEXT,
    manifest_json TEXT NOT NULL,
    extracted_at  TEXT NOT NULL,
    -- Submission that published this prototype; only it may update it. NULL for admin ingests.
    publisher_submission_id TEXT
);

CREATE TABLE IF NOT EXISTS documents (
    id           {serial},
    prototype_id TEXT NOT NULL REFERENCES prototypes(id) ON DELETE CASCADE,
    kind         TEXT NOT NULL,
    path         TEXT NOT NULL,
    content      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS diagrams (
    id           {serial},
    prototype_id TEXT NOT NULL REFERENCES prototypes(id) ON DELETE CASCADE,
    title        TEXT,
    source_path  TEXT NOT NULL,
    mermaid      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assets (
    prototype_id TEXT NOT NULL REFERENCES prototypes(id) ON DELETE CASCADE,
    path         TEXT NOT NULL,
    media_type   TEXT NOT NULL,
    content      {blob} NOT NULL,
    PRIMARY KEY (prototype_id, path)
);

-- Demo material added after publishing (videos, slides, screenshots, links).
-- No foreign key to prototypes: re-publishing or syncing a prototype replaces its row,
-- but must keep its demos. delete_prototype removes them explicitly.
CREATE TABLE IF NOT EXISTS demos (
    id           {serial},
    prototype_id TEXT NOT NULL,
    kind         TEXT NOT NULL CHECK (kind IN ('live', 'video', 'slides', 'screenshot', 'link')),
    title        TEXT NOT NULL,
    description  TEXT,
    url          TEXT,
    media_type   TEXT,
    content      {blob},
    step_id      TEXT,
    position     INTEGER NOT NULL,
    created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS demos_prototype ON demos(prototype_id, position);

-- Commands from the agent to one visitor's showroom UI (highlight, filter, openDetail,
-- startTour). The frontend polls them per session.
CREATE TABLE IF NOT EXISTS agent_commands (
    id           {serial},
    session_id   TEXT NOT NULL,
    type         TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS agent_commands_session ON agent_commands(session_id, id);

-- Chat requests per hashed IP, for the hourly rate limit (rows older than an hour are pruned).
CREATE TABLE IF NOT EXISTS chat_requests (
    id         {serial},
    ip_hash    TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS chat_requests_ip ON chat_requests(ip_hash, created_at);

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

CREATE TABLE IF NOT EXISTS submissions (
    id              TEXT PRIMARY KEY,
    github_url      TEXT NOT NULL,
    status          TEXT NOT NULL CHECK (status IN ('pending', 'draft', 'failed', 'published')),
    manifest_json   TEXT NOT NULL,
    documents_json  TEXT NOT NULL,
    diagrams_json   TEXT NOT NULL,
    commit_sha      TEXT,
    error           TEXT,
    prototype_id    TEXT,
    edit_token_hash TEXT NOT NULL,
    ip_hash         TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS submissions_ip ON submissions(ip_hash, created_at);

CREATE TABLE IF NOT EXISTS submission_assets (
    submission_id TEXT NOT NULL REFERENCES submissions(id) ON DELETE CASCADE,
    path          TEXT NOT NULL,
    media_type    TEXT NOT NULL,
    content       {blob} NOT NULL,
    PRIMARY KEY (submission_id, path)
);

-- Events intentionally have no foreign key to prototypes: re-ingesting a
-- prototype must not wipe its analytics. Deleting a visitor removes their events.
CREATE TABLE IF NOT EXISTS events (
    id           {serial},
    visitor_id   TEXT REFERENCES visitors(id) ON DELETE CASCADE,
    prototype_id TEXT NOT NULL,
    type         TEXT NOT NULL,
    step_id      TEXT,
    payload_json TEXT NOT NULL,
    created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_prototype ON events(prototype_id, created_at);
"""

SQLITE_TYPES = {"serial": "INTEGER PRIMARY KEY", "blob": "BLOB"}
POSTGRES_TYPES = {"serial": "BIGSERIAL PRIMARY KEY", "blob": "BYTEA"}


class Connection:
    """Thin wrapper so the rest of the code doesn't care which database is used.

    Rows support `row["column"]` and `dict(row)` on both backends.
    """

    def __init__(self, raw: Any, dialect: str):
        self.raw = raw
        self.dialect = dialect
        self._depth = 0

    def execute(self, sql: str, params: Sequence[Any] = ()) -> Any:
        return self.raw.execute(self._sql(sql), params)

    def executemany(self, sql: str, rows: Sequence[Sequence[Any]]) -> None:
        if not rows:
            return
        if self.dialect == "postgres":
            with self.raw.cursor() as cursor:
                cursor.executemany(self._sql(sql), rows)
        else:
            self.raw.executemany(sql, rows)

    @contextmanager
    def transaction(self, lock: str | None = None) -> Iterator[None]:
        """Run a block atomically. Nested calls join the outer transaction.

        With `lock`, concurrent transactions using the same lock key run one after another
        (Postgres advisory lock; SQLite serializes all writers with BEGIN IMMEDIATE).
        """
        if self._depth:
            self._depth += 1
            try:
                yield
            finally:
                self._depth -= 1
            return

        self._depth = 1
        try:
            if self.dialect == "postgres":
                with self.raw.transaction():
                    if lock:
                        self.raw.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (lock,))
                    yield
            else:
                self.raw.execute("BEGIN IMMEDIATE")
                try:
                    yield
                except BaseException:
                    self.raw.execute("ROLLBACK")
                    raise
                self.raw.execute("COMMIT")
        finally:
            self._depth = 0

    def init_schema(self) -> None:
        if self.dialect == "postgres":
            self.raw.execute(SCHEMA.format(**POSTGRES_TYPES))
            self.raw.execute(
                "ALTER TABLE prototypes ADD COLUMN IF NOT EXISTS publisher_submission_id TEXT"
            )
        else:
            self.raw.executescript(SCHEMA.format(**SQLITE_TYPES))
            columns = {row["name"] for row in self.raw.execute("PRAGMA table_info(prototypes)")}
            if "publisher_submission_id" not in columns:
                self.raw.execute("ALTER TABLE prototypes ADD COLUMN publisher_submission_id TEXT")

    def close(self) -> None:
        self.raw.close()

    def _sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.dialect == "postgres" else sql


def connect(database_url: str | None, sqlite_path: Path) -> Connection:
    if database_url:
        import psycopg
        from psycopg.rows import dict_row

        raw = psycopg.connect(database_url, autocommit=True, row_factory=dict_row)
        return Connection(raw, "postgres")

    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    raw = sqlite3.connect(sqlite_path, check_same_thread=False, isolation_level=None)
    raw.row_factory = sqlite3.Row
    raw.execute("PRAGMA foreign_keys = ON")
    raw.execute("PRAGMA journal_mode = WAL")
    return Connection(raw, "sqlite")
