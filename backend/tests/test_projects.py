import uuid

import pytest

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
    }
    assert invoice["topic"] == "Finance"
    assert invoice["contacts"][0]["email"] == "ledger-team@example.org"
    assert client.get("/api/projects/nope").status_code == 404


def test_topics_and_filter(client):
    assert client.get("/api/topics").json() == ["Finance", "Productivity"]
    assert [p["id"] for p in client.get("/api/projects?topic=finance").json()] == ["invoice-ai"]


@pytest.fixture
def session():
    return f"/api/sessions/{uuid.uuid4()}/commands"


@pytest.mark.parametrize(
    "command",
    [
        {"type": "highlight", "payload": {"ids": ["invoice-ai", "meeting-notes"]}},
        {"type": "filter", "payload": {"topic": "finance"}},
        {"type": "filter", "payload": {"topic": None}},
        {"type": "openDetail", "payload": {"id": "invoice-ai"}},
        {"type": "startTour", "payload": {"id": "meeting-notes"}},
    ],
)
def test_valid_commands_are_stored_and_polled(client, session, command):
    created = client.post(session, json=command, headers=ADMIN)
    assert created.status_code == 201
    polled = client.get(session).json()
    assert [c["type"] for c in polled] == [command["type"]]
    assert client.get(f"{session}?after={polled[-1]['id']}").json() == []


def test_filter_topic_is_normalized(client, session):
    client.post(session, json={"type": "filter", "payload": {"topic": "finance"}}, headers=ADMIN)
    assert client.get(session).json()[0]["payload"] == {"topic": "Finance"}


@pytest.mark.parametrize(
    "command",
    [
        {"type": "highlight", "payload": {"ids": ["invented"]}},
        {"type": "filter", "payload": {"topic": "Space"}},
        {"type": "openDetail", "payload": {"id": "invented"}},
        {"type": "startTour", "payload": {"id": "invented"}},
        {"type": "deleteAll", "payload": {}},
    ],
)
def test_invalid_commands_are_rejected(client, session, command):
    assert client.post(session, json=command, headers=ADMIN).status_code == 422
    assert client.get(session).json() == []


def test_commands_need_admin_and_are_per_session(client, session):
    command = {"type": "openDetail", "payload": {"id": "invoice-ai"}}
    assert client.post(session, json=command).status_code == 401
    client.post(session, json=command, headers=ADMIN)
    assert client.get(f"/api/sessions/{uuid.uuid4()}/commands").json() == []
    assert client.get("/api/sessions/not-a-uuid/commands").status_code == 400


def test_issue_command_for_the_agent(client):
    from showroom.commands import CommandError, issue_command
    from showroom.db import connect

    settings = client.app.state.settings
    conn = connect(settings.database_url, settings.sqlite_path)
    sid = str(uuid.uuid4())
    issue_command(conn, sid, {"type": "highlight", "payload": {"ids": ["invoice-ai"]}})
    with pytest.raises(CommandError, match="unknown project"):
        issue_command(conn, sid, {"type": "startTour", "payload": {"id": "x"}})
    conn.close()
    assert len(client.get(f"/api/sessions/{sid}/commands").json()) == 1
