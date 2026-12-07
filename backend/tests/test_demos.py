import pytest
from test_submissions import DRAFT, fake_harvester

ADMIN = {"X-Admin-Token": "secret"}
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


@pytest.fixture
def published(client):
    """A prototype published through a submission; returns its edit-token headers."""
    client.app.state.harvester = fake_harvester
    body = client.post("/api/submissions", json={"github_url": "https://github.com/t/bot"}).json()
    headers = {"X-Edit-Token": body["edit_token"]}
    draft = DRAFT | {"limits": ["x"]}
    client.put(f"/api/submissions/{body['id']}", json={"manifest": draft}, headers=headers)
    assert client.post(f"/api/submissions/{body['id']}/publish", headers=headers).status_code == 200
    return headers


def add_link(client, headers, **overrides):
    demo = {"kind": "video", "title": "Walkthrough", "url": "https://youtu.be/abc"} | overrides
    return client.post("/api/prototypes/meeting-bot/demos", json=demo, headers=headers)


def test_team_adds_link_and_file(client, published):
    assert add_link(client, published).status_code == 201
    upload = client.post(
        "/api/prototypes/meeting-bot/demos/upload",
        data={"kind": "screenshot", "title": "Summary view", "step_id": "s1"},
        files={"file": ("summary.png", PNG, "image/png")},
        headers=published,
    )
    assert upload.status_code == 201
    file_url = upload.json()["file_url"]

    demos = client.get("/api/prototypes/meeting-bot/demos").json()
    assert [d["kind"] for d in demos] == ["video", "screenshot"]
    assert demos[1]["step_id"] == "s1"

    served = client.get(file_url)
    assert served.content == PNG
    assert served.headers["content-security-policy"].startswith("sandbox")

    context = client.get("/api/prototypes/meeting-bot/context").json()
    assert len(context["demos"]) == 2


def test_demos_survive_republishing(client):
    client.app.state.harvester = fake_harvester
    body = client.post("/api/submissions", json={"github_url": "https://github.com/t/bot"}).json()
    headers = {"X-Edit-Token": body["edit_token"]}
    url = f"/api/submissions/{body['id']}"
    client.put(url, json={"manifest": DRAFT | {"limits": ["x"]}}, headers=headers)
    client.post(f"{url}/publish", headers=headers)
    add_link(client, headers)

    # The team edits and publishes again: the prototype row is replaced, demos stay
    client.put(url, json={"manifest": DRAFT | {"limits": ["y"]}}, headers=headers)
    assert client.post(f"{url}/publish", headers=headers).status_code == 200
    assert len(client.get("/api/prototypes/meeting-bot/demos").json()) == 1


def test_admin_can_add_to_any_prototype(client):
    response = client.post(
        "/api/prototypes/invoice-ai/demos",
        json={"kind": "live", "title": "Live app", "url": "https://invoice.example.org"},
        headers=ADMIN,
    )
    assert response.status_code == 201


@pytest.mark.parametrize("headers", [{}, {"X-Edit-Token": "wrong"}, {"X-Admin-Token": "wrong"}])
def test_others_cannot_add(client, published, headers):
    assert add_link(client, headers).status_code == 401


def test_other_teams_token_does_not_work_for_seeded_prototype(client, published):
    response = client.post(
        "/api/prototypes/invoice-ai/demos",
        json={"kind": "link", "title": "x", "url": "https://x.org"},
        headers=published,
    )
    assert response.status_code == 401


@pytest.mark.parametrize(
    "filename, content, kind",
    [
        ("evil.svg", b"<svg onload=alert(1)>", "screenshot"),
        ("fake.png", b"<html>not a png</html>", "screenshot"),
        ("slides.pptx", PNG, "slides"),
        ("clip.mp4", PNG, "video"),
        ("x.png", PNG, "link"),
    ],
)
def test_bad_uploads_are_rejected(client, published, filename, content, kind):
    response = client.post(
        "/api/prototypes/meeting-bot/demos/upload",
        data={"kind": kind, "title": "x"},
        files={"file": (filename, content, "application/octet-stream")},
        headers=published,
    )
    assert response.status_code == 400


def test_upload_size_limit(client, published):
    big = PNG + b"\x00" * (4 * 1024 * 1024)
    response = client.post(
        "/api/prototypes/meeting-bot/demos/upload",
        data={"kind": "screenshot", "title": "x"},
        files={"file": ("big.png", big, "image/png")},
        headers=published,
    )
    assert response.status_code == 413


def test_link_must_be_https_and_step_must_exist(client, published):
    assert add_link(client, published, url="javascript:alert(1)").status_code == 422
    assert add_link(client, published, url="http://insecure.org").status_code == 422
    assert add_link(client, published, step_id="nope").status_code == 400


def test_delete_demo_and_prototype(client, published):
    demo_id = add_link(client, published).json()["id"]
    path = f"/api/prototypes/meeting-bot/demos/{demo_id}"
    assert client.delete(path, headers=published).status_code == 204
    assert client.get("/api/prototypes/meeting-bot/demos").json() == []

    add_link(client, published)
    assert client.delete("/api/prototypes/meeting-bot", headers=ADMIN).status_code == 204
    assert client.get("/api/prototypes/meeting-bot/demos").status_code == 404
