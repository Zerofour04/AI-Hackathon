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
    assert Project.from_manifest(manifest.model_copy(update={"preview": None})).preview_url is None


def test_free_text_team_contact_does_not_break_the_card():
    from pathlib import Path

    from showroom.manifest.loader import load_manifest
    from showroom.manifest.schema import Team
    from showroom.models import Project

    repo = Path(__file__).resolve().parents[2] / "prototypes" / "invoice-ai"
    base = load_manifest(repo).model_copy(update={"contacts": []})
    slack = base.model_copy(update={"team": Team(name="Team Ledger", contact="Slack #ledger")})
    assert Project.from_manifest(slack).contacts[0].model_dump() == {
        "name": "Team Ledger",
        "role": "Team",
        "email": None,
    }
    empty = base.model_copy(update={"team": Team(name="  ", contact=None)})
    assert Project.from_manifest(empty).contacts == []
    long = base.model_copy(update={"team": Team(name="x" * 300, contact="a@b.io")})
    assert len(Project.from_manifest(long).contacts[0].name) == 100
