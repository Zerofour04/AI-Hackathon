ADMIN = {"X-Admin-Token": "secret"}


def test_projects_have_card_fields(client):
    projects = client.get("/api/projects").json()
    assert [p["id"] for p in projects] == ["invoice-ai", "meeting-notes"]
    invoice = client.get("/api/projects/invoice-ai").json()
    assert set(invoice) == {
        "id",
        "title",
        "topic",
        "size",
        "goal",
        "challenges",
        "learnings",
        "links",
        "contacts",
        "preview_url",
    }
    assert invoice["topic"] == "Finance"
    assert invoice["contacts"][0]["email"] == "ledger-team@example.org"
    assert client.get("/api/projects/nope").status_code == 404


def test_topics_and_filter(client):
    assert client.get("/api/topics").json() == ["Finance", "Productivity"]
    assert [p["id"] for p in client.get("/api/projects?topic=finance").json()] == ["invoice-ai"]


def test_preview_url_comes_from_the_manifest():
    from pathlib import Path

    from showroom.manifest.loader import load_manifest
    from showroom.models import Project

    repo = Path(__file__).resolve().parents[2] / "prototypes" / "invoice-ai"
    manifest = load_manifest(repo).model_copy(update={"preview": "assets/preview.gif"})
    assert (
        Project.from_manifest(manifest).preview_url == "/api/assets/invoice-ai/assets/preview.gif"
    )
    assert "assets/preview.gif" in manifest.referenced_files()
    assert Project.from_manifest(load_manifest(repo)).preview_url is None
