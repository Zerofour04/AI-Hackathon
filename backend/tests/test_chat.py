import json

import pytest
from conftest import BACKENDS, make_settings
from fastapi.testclient import TestClient

from showroom.app import create_app
from showroom.chat import ShowStep, TextDelta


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


def actions(got):
    return [data for kind, data in got if kind == "action"]


def use(client, agent):
    client.app.state.agent = agent


def test_fallback_agent_streams_text_action_and_done(client):
    response = ask(client)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    got = events(response)
    assert got[-1] == ("done", {})
    assert actions(got) == [{"type": "startTour", "id": "invoice-ai", "stepId": "upload"}]
    text = "".join(data["delta"] for kind, data in got if kind == "text")
    assert "not connected" in text and "cannot do" in text


def test_fallback_walks_to_the_next_step(client):
    got = events(ask(client, demo_state={"current_step": "upload"}))
    assert actions(got) == [{"type": "showStep", "stepId": "review"}]


def test_chat_without_project_filters_by_topic(client):
    body = {"messages": [{"role": "user", "content": "Show me finance projects"}]}
    got = events(client.post("/api/chat", json=body))
    assert actions(got) == [
        {"type": "filter", "topic": "Finance"},
        {"type": "highlight", "ids": ["invoice-ai"]},
    ]


def test_agent_gets_catalog_and_no_bundle_without_project(client):
    seen = {}

    async def agent(messages, catalog, bundle, demo_state, memory):
        seen.update(catalog=catalog, bundle=bundle)
        yield TextDelta("ok")

    use(client, agent)
    client.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert seen["bundle"] is None
    assert {(e.id, e.topic) for e in seen["catalog"]} == {
        ("invoice-ai", "Finance"),
        ("meeting-notes", "Productivity"),
    }


def test_commands_with_unknown_ids_are_dropped(client):
    async def agent(messages, catalog, bundle, demo_state, memory):
        yield TextDelta("Here: ")
        yield {"type": "showStep", "stepId": "invented"}
        yield {"type": "highlightAnchor", "anchorId": "invented"}
        yield {"type": "highlight", "ids": ["invoice-ai", "invented"]}
        yield {"type": "filter", "topic": "Invented"}
        yield {"type": "openDetail", "id": "invented"}
        yield {"type": "startTour", "id": "invoice-ai", "stepId": "invented"}
        yield {"type": "showDiagram", "index": 99}
        yield {"type": "teleport"}
        yield {"type": "showStep", "stepId": "costs", "extra": 1}
        # valid ones
        yield {"type": "highlightAnchor", "anchorId": "cost-summary"}
        yield ShowStep(type="showStep", stepId="costs")
        yield {"type": "filter", "topic": "finance"}  # normalised to the stored spelling
        yield {"type": "filter", "topic": None}
        yield {"type": "highlight", "ids": []}
        yield {"type": "closeDetail"}
        yield {"type": "endTour"}

    use(client, agent)
    got = events(ask(client))
    assert actions(got) == [
        {"type": "highlightAnchor", "anchorId": "cost-summary"},
        {"type": "showStep", "stepId": "costs"},
        {"type": "filter", "topic": "Finance"},
        {"type": "filter", "topic": None},
        {"type": "highlight", "ids": []},
        {"type": "closeDetail"},
        {"type": "endTour"},
    ]
    assert got[-1][0] == "done"


def test_step_ids_follow_the_project_the_agent_opens(client):
    async def agent(messages, catalog, bundle, demo_state, memory):
        yield {"type": "showStep", "stepId": "summary"}  # no project open yet: dropped
        yield {"type": "openDetail", "id": "meeting-notes"}
        yield {"type": "showStep", "stepId": "summary"}
        yield {"type": "highlightAnchor", "anchorId": "cost-summary"}  # invoice-ai's: dropped

    use(client, agent)
    got = events(client.post("/api/chat", json={"messages": [{"role": "user", "content": "x"}]}))
    assert actions(got) == [
        {"type": "openDetail", "id": "meeting-notes"},
        {"type": "showStep", "stepId": "summary"},
    ]


def test_step_and_anchor_ids_are_checked_against_the_named_project(client):
    async def agent(messages, catalog, bundle, demo_state, memory):
        yield {"type": "showStep", "id": "meeting-notes", "stepId": "summary"}
        yield {
            "type": "showStep",
            "id": "meeting-notes",
            "stepId": "costs",
        }  # invoice-ai's: dropped
        yield {
            "type": "highlightAnchor",
            "id": "meeting-notes",
            "anchorId": "cost-summary",
        }  # dropped
        yield {"type": "highlightAnchor", "id": "invoice-ai", "anchorId": "cost-summary"}

    use(client, agent)
    got = events(ask(client))  # Invoice AI is open
    assert actions(got) == [
        {"type": "showStep", "id": "meeting-notes", "stepId": "summary"},
        {"type": "highlightAnchor", "id": "invoice-ai", "anchorId": "cost-summary"},
    ]


def test_agent_gets_memory_messages_and_bundle(client):
    seen = {}

    async def agent(messages, catalog, bundle, demo_state, memory):
        seen.update(memory=memory, messages=messages, state=demo_state, bundle=bundle)
        yield TextDelta("ok")

    use(client, agent)
    visitor = client.post("/api/visitors", json={"consent": True}).json()["id"]
    client.put(f"/api/visitors/{visitor}/memory", json={"summary": "asked about SAP"})
    ask(client, visitor_id=visitor, demo_state={"current_step": "x"})
    assert seen["memory"].summary == "asked about SAP"
    assert seen["messages"][0].content == "Does this work with SAP?"
    assert seen["state"] == {"current_step": "x"}
    assert seen["bundle"].manifest.id == "invoice-ai"


def test_agent_error_becomes_error_event(client):
    async def agent(messages, catalog, bundle, demo_state, memory):
        yield TextDelta("start")
        raise RuntimeError("boom")

    use(client, agent)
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
