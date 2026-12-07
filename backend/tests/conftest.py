import os

import pytest
from fastapi.testclient import TestClient

from showroom.app import create_app
from showroom.config import REPO_ROOT, Settings

# Tests always run against SQLite; set TEST_DATABASE_URL to also run them against Postgres.
# Warning: all showroom tables in that database are dropped.
BACKENDS = ["sqlite"] + (["postgres"] if os.environ.get("TEST_DATABASE_URL") else [])
TABLES = ", ".join(
    [
        "agent_commands",
        "chat_requests",
        "demos",
        "submission_assets",
        "submissions",
        "events",
        "memory",
        "visitors",
        "assets",
        "diagrams",
        "documents",
        "prototypes",
    ]
)


def make_settings(backend: str, tmp_path, **overrides) -> Settings:
    database_url = None
    if backend == "postgres":
        import psycopg

        database_url = os.environ["TEST_DATABASE_URL"]
        with psycopg.connect(database_url, autocommit=True) as conn:
            conn.execute(f"DROP TABLE IF EXISTS {TABLES} CASCADE")
    values = {
        "data_dir": tmp_path,
        "database_url": database_url,
        "seed_dir": REPO_ROOT / "prototypes",
        "admin_token": "secret",
    }
    return Settings(**(values | overrides))


@pytest.fixture(params=BACKENDS)
def client(request, tmp_path):
    with TestClient(create_app(make_settings(request.param, tmp_path))) as client:
        yield client
