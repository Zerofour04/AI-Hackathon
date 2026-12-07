import os

import pytest
from fastapi.testclient import TestClient

from showroom.app import create_app
from showroom.config import REPO_ROOT, Settings

# Tests always run against SQLite; set TEST_DATABASE_URL to also run them against Postgres.
# Warning: all showroom tables in that database are dropped.
BACKENDS = ["sqlite"] + (["postgres"] if os.environ.get("TEST_DATABASE_URL") else [])
TABLES = "events, memory, visitors, assets, diagrams, documents, prototypes"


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


def test_seeded_prototypes_are_listed(client):
    response = client.get("/api/prototypes")
    assert response.status_code == 200
    ids = {p["id"]: p["mode"] for p in response.json()}
    assert ids == {"invoice-ai": "live", "meeting-notes": "captured"}


def test_context_bundle_contains_docs_and_diagrams(client):
    bundle = client.get("/api/prototypes/invoice-ai/context").json()
    assert bundle["manifest"]["limits"]
    assert {d["kind"] for d in bundle["documents"]} == {"readme", "faq"}
    assert bundle["diagrams"][0]["title"] == "Architecture"
    assert bundle["diagrams"][0]["mermaid"].startswith("flowchart LR")
    assert bundle["source"]["kind"] == "local"


def test_captured_assets_are_served(client):
    manifest = client.get("/api/prototypes/meeting-notes").json()
    image = manifest["steps"][0]["image"]
    response = client.get(f"/api/assets/meeting-notes/{image}")
    assert response.status_code == 200
    assert "svg" in response.headers["content-type"]
    assert response.headers["content-security-policy"].startswith("sandbox")
    assert response.headers["x-content-type-options"] == "nosniff"


def test_unknown_prototype_returns_404(client):
    assert client.get("/api/prototypes/nope/context").status_code == 404


def test_admin_token_required_for_registration(client):
    response = client.post("/api/prototypes", json={"github_url": "https://github.com/a/b"})
    assert response.status_code == 401


def test_invalid_github_url_is_rejected(client):
    response = client.post(
        "/api/prototypes",
        json={"github_url": "https://gitlab.com/a/b"},
        headers={"X-Admin-Token": "secret"},
    )
    assert response.status_code == 400


def test_visitor_memory_lifecycle(client):
    assert client.post("/api/visitors", json={"consent": False}).status_code == 400

    visitor_id = client.post("/api/visitors", json={"consent": True}).json()["id"]
    memory_url = f"/api/visitors/{visitor_id}/memory"
    assert client.get(memory_url).json()["summary"] == ""

    client.put(memory_url, json={"summary": "Asked about SAP integration."})
    assert client.get(memory_url).json()["summary"] == "Asked about SAP integration."

    event = {"prototype_id": "invoice-ai", "type": "question_asked", "visitor_id": visitor_id}
    assert client.post("/api/events", json=event).status_code == 204

    assert client.delete(f"/api/visitors/{visitor_id}").status_code == 204
    assert client.get(memory_url).status_code == 404


def test_writes_fail_closed_without_admin_token(tmp_path):
    settings = make_settings("sqlite", tmp_path, seed_dir=None, admin_token=None)
    with TestClient(create_app(settings)) as client:
        response = client.post("/api/prototypes", json={"github_url": "https://github.com/a/b"})
        assert response.status_code == 503
