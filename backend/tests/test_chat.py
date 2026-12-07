import json

import pytest
from conftest import BACKENDS, make_settings
from fastapi.testclient import TestClient

from showroom.app import create_app
from showroom.chat import Action, TextDelta


def events(response):
    """Parse an SSE body into (event, data) pairs."""
    out = []
    for block in response.text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def ask(client, text="Does this work with SAP?", **extra):
    body = {"prototype_id": "invoice-ai", "messages": [{"role": "user", "content": text}]}
    return client.post("/api/chat", json=body | extra)


def test_fallback_agent_streams_text_action_and_done(client):
    response = ask(client)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    got = events(response)
    assert got[-1] == ("done", {})
    assert ("action", {"type": "show_step", "step_id": "upload"}) in got
    text = "".join(data["delta"] for kind, data in got if kind == "text")
    assert "not connected" in text and "cannot do" in text


def test_fallback_walks_to_the_next_step(client):
    got = events(ask(client, demo_state={"current_step": "upload"}))
    assert [d for k, d in got if k == "action"] == [{"type": "show_step", "step_id": "review"}]


def test_unknown_action_ids_are_dropped(client):
    async def agent(bundle, messages, demo_state, memory):
        yield TextDelta("Here: ")
        yield Action("show_step", step_id="invented")
        yield Action("highlight_anchor", anchor_id="invented")
        yield Action("highlight_anchor", anchor_id="cost-summary")

    client.app.state.agent = agent
    got = events(ask(client))
    actions = [d for k, d in got if k == "action"]
    assert actions == [{"type": "highlight_anchor", "anchor_id": "cost-summary"}]
    assert got[-1][0] == "done"


def test_agent_gets_memory_and_messages(client):
    seen = {}

    async def agent(bundle, messages, demo_state, memory):
        seen.update(memory=memory, messages=messages, state=demo_state)
        yield TextDelta("ok")

    client.app.state.agent = agent
    visitor = client.post("/api/visitors", json={"consent": True}).json()["id"]
    client.put(f"/api/visitors/{visitor}/memory", json={"summary": "asked about SAP"})
    ask(client, visitor_id=visitor, demo_state={"current_step": "x"})
    assert seen["memory"].summary == "asked about SAP"
    assert seen["messages"][0].content == "Does this work with SAP?"
    assert seen["state"] == {"current_step": "x"}


def test_agent_error_becomes_error_event(client):
    async def agent(bundle, messages, demo_state, memory):
        yield TextDelta("start")
        raise RuntimeError("boom")

    client.app.state.agent = agent
    got = events(ask(client))
    assert got[-1] == ("error", {"message": "the agent failed; please try again"})


def test_unknown_prototype_and_bad_request(client):
    body = {"prototype_id": "nope", "messages": [{"role": "user", "content": "hi"}]}
    assert client.post("/api/chat", json=body).status_code == 404
    empty = body | {"prototype_id": "invoice-ai", "messages": []}
    assert client.post("/api/chat", json=empty).status_code == 422


@pytest.fixture(params=BACKENDS)
def limited(request, tmp_path):
    settings = make_settings(request.param, tmp_path, chat_per_hour=2)
    with TestClient(create_app(settings)) as c:
        yield c


def test_rate_limit(limited):
    assert ask(limited).status_code == 200
    assert ask(limited).status_code == 200
    assert ask(limited).status_code == 429
