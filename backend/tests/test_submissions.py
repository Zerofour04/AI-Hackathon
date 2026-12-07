import pytest

from showroom.harvest import HarvestError, HarvestResult
from showroom.models import AssetFile

URL = "https://github.com/team/meeting-bot"

DRAFT = {
    "id": "meeting-bot",
    "name": "Meeting Bot",
    "one_liner": "Summarises meetings.",
    "problem": "Notes get lost.",
    "audience": ["team leads"],
    "team": {"name": "Team Bot"},
    "demo": {"mode": "captured"},
    "steps": [
        {"id": f"s{i}", "title": f"Step {i}", "explanation": "x", "image": f"shots/{i}.png"}
        for i in range(3)
    ],
    # "limits" missing on purpose: the team has to fill them in before publishing
}


def fake_harvester(url: str) -> HarvestResult:
    if "broken" in url:
        raise HarvestError("repository not found")
    return HarvestResult(
        manifest=DRAFT,
        documents=[{"kind": "readme", "path": "README.md", "content": "# Meeting Bot"}],
        diagrams=[],
        assets=[
            AssetFile(path=f"shots/{i}.png", media_type="image/png", content=b"\x89PNG")
            for i in range(3)
        ],
        commit_sha="abc123",
    )


@pytest.fixture
def api(client):
    client.app.state.harvester = fake_harvester
    return client


def submit(api, url=URL):
    return api.post("/api/submissions", json={"github_url": url})


def test_submit_edit_publish(api):
    created = submit(api)
    assert created.status_code == 201
    body = created.json()
    assert body["status"] == "draft"
    assert any(p.startswith("limits") for p in body["problems"])
    headers = {"X-Edit-Token": body["edit_token"]}
    sid = body["id"]

    # Not published yet: blocked by the missing limits, and not visible in the showroom
    assert api.post(f"/api/submissions/{sid}/publish", headers=headers).status_code == 422
    assert "meeting-bot" not in {p["id"] for p in api.get("/api/prototypes").json()}

    # The team fills in the limits
    edited = DRAFT | {"limits": ["English meetings only."]}
    updated = api.put(f"/api/submissions/{sid}", json={"manifest": edited}, headers=headers)
    assert updated.json()["problems"] == []

    published = api.post(f"/api/submissions/{sid}/publish", headers=headers)
    assert published.status_code == 200
    assert published.json()["status"] == "published"

    context = api.get("/api/prototypes/meeting-bot/context").json()
    assert context["source"]["url"] == URL
    assert context["source"]["commit_sha"] == "abc123"
    assert context["documents"][0]["content"] == "# Meeting Bot"
    assert api.get("/api/assets/meeting-bot/shots/0.png").content == b"\x89PNG"


def test_edit_token_is_required(api):
    sid = submit(api).json()["id"]
    assert api.get(f"/api/submissions/{sid}").status_code == 404
    assert api.get(f"/api/submissions/{sid}", headers={"X-Edit-Token": "wrong"}).status_code == 404


def test_failed_harvest_is_reported(api):
    body = submit(api, "https://github.com/team/broken").json()
    assert body["status"] == "failed"
    assert body["error"] == "repository not found"


def test_invalid_url_is_rejected(api):
    assert submit(api, "https://example.com/not-github").status_code == 400


def test_cannot_take_over_an_existing_prototype_id(api):
    body = submit(api).json()
    draft = DRAFT | {"id": "invoice-ai", "limits": ["x"]}  # used by a seeded prototype
    headers = {"X-Edit-Token": body["edit_token"]}
    api.put(f"/api/submissions/{body['id']}", json={"manifest": draft}, headers=headers)
    response = api.post(f"/api/submissions/{body['id']}/publish", headers=headers)
    assert response.status_code == 409


def test_missing_image_blocks_publishing(api):
    body = submit(api).json()
    steps = [dict(s) for s in DRAFT["steps"]]
    steps[0]["image"] = "shots/missing.png"
    draft = DRAFT | {"steps": steps, "limits": ["x"]}
    headers = {"X-Edit-Token": body["edit_token"]}
    view = api.put(f"/api/submissions/{body['id']}", json={"manifest": draft}, headers=headers)
    assert any("missing.png" in p for p in view.json()["problems"])


def test_rate_limit_per_ip(api):
    for _ in range(5):
        assert submit(api).status_code == 201
    assert submit(api).status_code == 429


def test_resubmitting_the_same_repo_cannot_overwrite_a_published_prototype(api):
    def publish_new(limits):
        body = submit(api).json()
        headers = {"X-Edit-Token": body["edit_token"]}
        draft = DRAFT | {"limits": limits}
        api.put(f"/api/submissions/{body['id']}", json={"manifest": draft}, headers=headers)
        return body, headers, api.post(f"/api/submissions/{body['id']}/publish", headers=headers)

    first, first_headers, response = publish_new(["Original limit."])
    assert response.status_code == 200

    _, _, attack = publish_new(["Hijacked."])
    assert attack.status_code == 409

    # The original team can still update its own prototype
    draft = DRAFT | {"limits": ["Updated limit."]}
    api.put(f"/api/submissions/{first['id']}", json={"manifest": draft}, headers=first_headers)
    again = api.post(f"/api/submissions/{first['id']}/publish", headers=first_headers)
    assert again.status_code == 200
    limits = api.get("/api/prototypes/meeting-bot").json()["limits"]
    assert limits == ["Updated limit."]


def test_spoofed_forwarded_header_is_ignored_outside_a_trusted_proxy(api):
    for _ in range(5):
        assert submit(api).status_code == 201
    spoofed = api.post(
        "/api/submissions", json={"github_url": URL}, headers={"X-Forwarded-For": "1.2.3.4"}
    )
    assert spoofed.status_code == 429


def test_basic_harvest_never_uses_the_server_token(monkeypatch):
    from showroom import harvest

    used_tokens = []

    class FakeClient:
        def __init__(self, token, max_bytes):
            used_tokens.append(token)
            raise harvest.HarvestError("stop")

    monkeypatch.setattr("showroom.ingestion.github.GitHubClient", FakeClient)
    monkeypatch.setenv("GITHUB_TOKEN", "server-secret")
    harvest.get_settings.cache_clear()
    with pytest.raises(harvest.HarvestError):
        harvest.basic_harvest(URL)
    harvest.get_settings.cache_clear()
    assert used_tokens == [None]


def test_ownership_is_not_inherited_after_the_prototype_was_deleted(api):
    def publish_new():
        body = submit(api).json()
        headers = {"X-Edit-Token": body["edit_token"]}
        draft = DRAFT | {"limits": ["x"]}
        api.put(f"/api/submissions/{body['id']}", json={"manifest": draft}, headers=headers)
        api.post(f"/api/submissions/{body['id']}/publish", headers=headers)
        return body["id"], headers

    old_id, old_headers = publish_new()
    admin = {"X-Admin-Token": "secret"}
    assert api.delete("/api/prototypes/meeting-bot", headers=admin).status_code == 204

    publish_new()  # another team now owns the id
    response = api.post(f"/api/submissions/{old_id}/publish", headers=old_headers)
    assert response.status_code == 409


def test_failed_harvest_still_counts_toward_the_limit(api):
    for _ in range(5):
        assert submit(api, "https://github.com/team/broken").json()["status"] == "failed"
    assert submit(api).status_code == 429


def valid_harvester(url: str) -> HarvestResult:
    result = fake_harvester(url)
    name = url.rstrip("/").rsplit("/", 1)[-1]
    manifest = DRAFT | {"id": name, "name": name.title(), "limits": ["English only."]}
    return result.model_copy(update={"manifest": manifest})


def test_valid_draft_is_published_at_once(api):
    api.app.state.harvester = valid_harvester
    body = submit(api).json()
    assert body["status"] == "published"
    assert body["prototype_id"] == "meeting-bot"
    assert "edit_token" in body
    assert "meeting-bot" in {p["id"] for p in api.get("/api/projects").json()}
    # the team can still edit and re-publish it with the edit token
    headers = {"X-Edit-Token": body["edit_token"]}
    edited = valid_harvester(URL).manifest | {"one_liner": "Better summary."}
    api.put(f"/api/submissions/{body['id']}", json={"manifest": edited}, headers=headers)
    assert api.post(f"/api/submissions/{body['id']}/publish", headers=headers).status_code == 200
    assert api.get("/api/projects/meeting-bot").json()["goal"] == "Better summary."


def test_draft_with_problems_or_taken_id_stays_a_draft(api):
    # missing limits: stays a draft
    assert submit(api).json()["status"] == "draft"
    # id of a seeded prototype: publishing would be refused, so it stays a draft
    api.app.state.harvester = valid_harvester
    body = submit(api, "https://github.com/someone/invoice-ai").json()
    assert body["status"] == "draft"
    assert api.get("/api/projects/invoice-ai").json()["title"] == "Invoice AI"


@pytest.fixture
def manual(tmp_path):
    from conftest import make_settings
    from fastapi.testclient import TestClient

    from showroom.app import create_app

    settings = make_settings("sqlite", tmp_path, auto_publish=False)
    with TestClient(create_app(settings)) as c:
        c.app.state.harvester = valid_harvester
        yield c


def test_auto_publish_can_be_turned_off(manual):
    assert submit(manual).json()["status"] == "draft"


GUESS = {"label": "Jane Doe (LinkedIn, unconfirmed)", "url": "https://www.linkedin.com/in/jane-doe"}
REPO_LINK = {"label": "GitHub", "url": URL}


def guessing_harvester(url: str) -> HarvestResult:
    """A valid draft with a LinkedIn profile that the opt-in people search only guessed."""
    result = valid_harvester(url)
    links = {"links": [REPO_LINK, GUESS]}
    return result.model_copy(update={"manifest": result.manifest | links})


def public_pages(api, prototype_id: str) -> list[str]:
    """Everything the showroom serves about a prototype; each of these routes reads the store."""
    paths = ["/api/prototypes", "/api/projects", "/api/topics", f"/api/projects/{prototype_id}"]
    paths += [f"/api/prototypes/{prototype_id}", f"/api/prototypes/{prototype_id}/context"]
    return [api.get(path).text for path in paths]


def confirm_guess_and_publish_again(api, body: dict) -> None:
    """The showroom never shows the guess and the draft keeps it, until the team confirms it."""
    headers = {"X-Edit-Token": body["edit_token"]}
    path = f"/api/submissions/{body['id']}"
    assert not any(GUESS["url"] in page for page in public_pages(api, "meeting-bot"))
    draft = api.get(path, headers=headers).json()
    assert draft["status"] == "published" and draft["problems"] == []
    assert draft["manifest"]["links"] == [REPO_LINK, GUESS]  # for the confirm screen
    # Confirm: the label without "unconfirmed", then publish again. update_draft has no status
    # check, and the second publish updates the prototype.
    confirmed = GUESS | {"label": "Jane Doe (LinkedIn)"}
    manifest = draft["manifest"] | {"links": [REPO_LINK, confirmed]}
    assert api.put(path, json={"manifest": manifest}, headers=headers).status_code == 200
    assert api.post(f"{path}/publish", headers=headers).status_code == 200
    links = api.get("/api/prototypes/meeting-bot").json()["links"]
    assert [link["label"] for link in links] == ["GitHub", "Jane Doe (LinkedIn)"]


def test_auto_publish_leaves_out_an_unconfirmed_link(api):
    api.app.state.harvester = guessing_harvester
    body = submit(api).json()
    assert body["status"] == "published"
    confirm_guess_and_publish_again(api, body)


def test_publish_leaves_out_an_unconfirmed_link(manual):
    manual.app.state.harvester = guessing_harvester
    body = submit(manual).json()
    assert body["status"] == "draft"
    headers = {"X-Edit-Token": body["edit_token"]}
    published = manual.post(f"/api/submissions/{body['id']}/publish", headers=headers)
    assert published.json()["status"] == "published"
    confirm_guess_and_publish_again(manual, body)
