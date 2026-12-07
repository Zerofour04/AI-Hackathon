"""Offline tests for the AI harvester: local repositories and a scripted model, no network."""

import asyncio
import functools
import json
import shutil
import time
from dataclasses import replace
from pathlib import Path

import httpx
import httpx2
import pytest
from openai import APIConnectionError, AsyncOpenAI

from showroom.agent import harvest as harvest_module
from showroom.agent import people
from showroom.agent.harvest import (
    CODE_FIELDS,
    NOT_DOCUMENTED,
    TOOL,
    Author,
    draft_schema,
    github_authors,
    harvest,
    harvest_directory,
)
from showroom.agent.llm import ToolCall
from showroom.agent.preview import Preview
from showroom.config import REPO_ROOT
from showroom.harvest import HarvestError, load_harvester
from showroom.ingestion.extract import MAX_ASSET_BYTES
from showroom.ingestion.github import GitHubError, RepoRef
from showroom.manifest.schema import Manifest
from showroom.submissions import validate_draft

REF = RepoRef("acme", "Receipt_Sorter", None)
SAMPLE = REPO_ROOT / "prototypes" / "meeting-notes"  # captured sample with a valid showroom.yaml
HANG = object()  # a model round that never answers
README = """# Receipt Sorter

Sorts receipts into folders. ![Upload screen](docs/upload.png)

Receipts pile up, and accountants lose hours sorting them. Handwriting is not supported yet.
See the [Docs](https://example.org/docs).

<img alt="Review screen" src="./docs/review.jpg" data-src="docs/lazy.png">

![Remote](https://example.org/remote.png) ![Escape](../outside.png) ![Big](big.png)

## Architecture

```mermaid
graph TD; Upload-->Sort
```
"""


class FakeLLM:
    """Scripted :class:`~showroom.agent.llm.LLMClient`: each stream plays the next round.

    :param rounds: Per round, the items to yield, an exception to raise, or :data:`HANG`.
    """

    def __init__(self, *rounds) -> None:
        """Keep the script; ``calls`` records what each stream received."""
        self.rounds = list(rounds)
        self.calls = []

    async def stream(self, transcript, tools, *, allow_tools=True):
        """Record the call, then play the next round."""
        self.calls.append({"transcript": list(transcript), "tools": tools})
        round_ = self.rounds.pop(0)
        if round_ is HANG:
            await asyncio.sleep(60)
        if isinstance(round_, Exception):
            raise round_
        for item in round_:
            yield item

    def tool_result(self, call, output):
        """Return a plain result item."""
        return {"call_id": call.id, "output": output}


class FakeGitHub:
    """Stand-in for the GitHubClient class: serves ``source`` as the repo, or fails."""

    def __init__(self, source: Path | None = None, error: Exception | None = None) -> None:
        """Keep the repo folder or the error to raise."""
        self.source, self.error = source, error

    def __call__(self, token, max_bytes):
        """Create the client; public submissions must never use GITHUB_TOKEN."""
        assert token is None
        return self

    def latest_commit_sha(self, ref):
        """Fail with the error, else return a fixed SHA."""
        if self.error:
            raise self.error
        return "abc123"

    def download(self, ref, sha, dest):
        """Copy the source folder like an unpacked tarball."""
        return shutil.copytree(self.source, dest / f"{ref.owner}-{ref.repo}-{sha}")

    def close(self):
        """Nothing to close."""


def claim(text: str, quote: str) -> dict:
    """A claim of the model: a text and the excerpt of the docs that states it."""
    return {"text": text, "quote": quote}


def draft(**changes) -> dict:
    """A model draft in the shape of the strict schema, with ``changes`` applied."""
    steps = [("Upload", "Upload", "docs/upload.png"), ("upload", "Review", "invented.png")]
    steps.append(("sort", "Sort", None))
    return {
        "name": "Receipt Sorter",
        "one_liner": claim("Sorts receipts into folders.", "Sorts receipts into folders."),
        "problem": claim("Receipts pile up.", "Receipts pile up, and accountants lose hours"),
        "audience": [claim("Accountants", "accountants lose hours sorting them")],
        "team": {"name": "", "contact": "ledger@example.org"},
        "steps": [
            {"id": id_, "title": title, "explanation": f"{title} a receipt.", "anchor": None}
            | {"image": image, "regions": []}
            for id_, title, image in steps
        ],
        "limits": [],
        "topic": "Finance",
        "size": None,
        "goal": None,
        "challenges": [],
        "learnings": [],
        "links": [{"label": "Docs", "url": "https://example.org/docs"}],
        "contacts": [],
    } | changes


def save(arguments: dict, call_id: str = "call-1") -> list:
    """A model round that calls the tool with ``arguments``."""
    return [ToolCall(id=call_id, name=TOOL, arguments=json.dumps(arguments))]


FAKE_PREVIEW = Preview(gif=b"GIF89a planet", png=b"PNG planet", source="procedural")


@pytest.fixture(autouse=True)
def fake_preview(monkeypatch):
    """A fixed planet: the real one takes about 3 s per harvest."""
    monkeypatch.setattr(harvest_module, "procedural_preview", lambda *args, **kwargs: FAKE_PREVIEW)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A prototype folder without showroom.yaml: README, FAQ, two images, and decoys."""
    repo = tmp_path / "repo"
    (repo / "docs").mkdir(parents=True)
    (repo / "README.md").write_text(README)
    (repo / "docs" / "FAQ.md").write_text("# FAQ\n\nIs it free? Yes.\n")
    (repo / "CHANGELOG.md").write_text("# Changelog\n\nv1\n")
    (repo / "docs" / "upload.png").write_bytes(b"png")
    (repo / "docs" / "review.jpg").write_bytes(b"jpg")
    (repo / "big.png").write_bytes(b"0" * (MAX_ASSET_BYTES + 1))
    (tmp_path / "outside.png").write_bytes(b"png")
    return repo


def test_repo_without_manifest_gives_a_draft_that_passes_validation(repo):
    """Docs, images and diagrams are harvested; code sets what the model must not guess."""
    llm = FakeLLM(save(draft()))
    result = harvest_directory(repo, REF, "abc123", llm=llm)

    assets = [asset.path for asset in result.assets]
    assert validate_draft(result.manifest, assets) == []
    # Only local images inside the folder: no URL, nothing outside, nothing over 4 MB; then the
    # planet preview.
    assert assets == ["docs/upload.png", "docs/review.jpg", "preview.gif"]
    manifest = result.manifest
    assert manifest["id"] == "receipt-sorter"
    assert manifest["demo"] == {"mode": "captured"}
    assert manifest["team"] == {"name": "acme", "contact": None}  # no scraped email
    assert [(step["id"], step["image"]) for step in manifest["steps"]] == [
        ("upload", "docs/upload.png"),
        ("upload-2", "docs/review.jpg"),  # an invented path gets an unused image
        ("sort", "docs/upload.png"),  # no unused image left: one is reused
    ]
    assert manifest["limits"] == [NOT_DOCUMENTED]
    assert manifest["links"][0] == {
        "label": "GitHub",
        "url": "https://github.com/acme/Receipt_Sorter",
    }
    assert manifest["docs"] == {"readme": "README.md", "faq": "docs/FAQ.md", "extra": []}
    assert [(doc.kind, doc.path) for doc in result.documents] == [
        ("readme", "README.md"),
        ("faq", "docs/FAQ.md"),
    ]
    assert [diagram.mermaid for diagram in result.diagrams] == ["graph TD; Upload-->Sort"]
    assert result.commit_sha == "abc123"

    (call,) = llm.calls
    prompt = call["transcript"][1]["content"]
    assert "- docs/upload.png (alt text: Upload screen; shown in README.md)" in prompt
    assert "Is it free?" in prompt and "Changelog" not in prompt


def test_valid_showroom_yaml_is_kept_without_a_model_call(tmp_path, monkeypatch):
    """A monorepo folder with a valid showroom.yaml takes the basic path: no model call."""
    shutil.copytree(SAMPLE, tmp_path / "repo" / "apps" / "meeting-notes")
    monkeypatch.setattr(harvest_module, "GitHubClient", FakeGitHub(tmp_path / "repo"))
    monkeypatch.setattr(harvest_module, "_ask", None)  # any model call would fail

    result = harvest("https://github.com/acme/hack/tree/main/apps/meeting-notes")

    assert load_harvester("showroom.agent.harvest:harvest") is harvest  # the HARVESTER value
    assert result.commit_sha == "abc123"
    assert result.manifest["id"] == "meeting-notes"
    assert validate_draft(result.manifest, [asset.path for asset in result.assets]) == []


@pytest.mark.parametrize(
    ("fixed", "problems"),
    [(True, 0), (False, 1)],
    ids=["fixed-by-repair", "still-open"],
)
def test_problems_go_back_to_the_model_once(repo, fixed, problems):
    """Open problems are sent back once; the best draft is returned even if problems remain."""
    two_steps = draft(steps=draft()["steps"][:2])
    llm = FakeLLM(save(two_steps), save(draft() if fixed else two_steps, "call-2"))

    result = harvest_directory(repo, REF, llm=llm)

    assert len(llm.calls) == 2
    feedback = llm.calls[1]["transcript"][-1]
    assert feedback["call_id"] == "call-1"
    assert feedback["output"].startswith("Not saved.")
    assert "steps: List should have at least 3 items" in feedback["output"]
    assets = [asset.path for asset in result.assets]
    assert len(validate_draft(result.manifest, assets)) == problems


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (RuntimeError("OpenAI response failed: sk-secret"), r"not available.*\(RuntimeError\)"),
        (
            APIConnectionError(request=httpx2.Request("POST", "https://api.openai.com")),
            r"not available.*\(APIConnectionError\)",
        ),
        (HANG, "did not answer in time"),
    ],
    ids=["failed-response", "connection", "timeout"],
)
def test_model_errors_become_readable_harvest_errors(repo, monkeypatch, error, message):
    """A failing model call raises HarvestError with a short message and no details."""
    monkeypatch.setattr(harvest_module, "LLM_TIMEOUT_S", 0.05)
    with pytest.raises(HarvestError, match=message) as caught:
        harvest_directory(repo, REF, llm=FakeLLM(error))
    assert "sk-secret" not in str(caught.value)


def test_missing_api_key_becomes_a_harvest_error(repo, monkeypatch):
    """Without OPENAI_API_KEY the AI path fails with a message for the team."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_ADMIN_KEY", raising=False)
    monkeypatch.setattr(harvest_module, "openai_api_key", lambda: None)  # no backend/.env key
    with pytest.raises(HarvestError, match="no OpenAI API key"):
        harvest_directory(repo, REF)


def test_default_client_sends_a_strict_call_with_the_harvest_model(repo, monkeypatch):
    """Over the real SDK: one request with OPENAI_HARVEST_MODEL and the derived strict schema."""
    requests = mock_openai(monkeypatch, draft())
    monkeypatch.setenv("OPENAI_HARVEST_MODEL", "test-model")

    result = harvest_directory(repo, REF)

    (request,) = requests
    assert request["model"] == "test-model"
    (tool,) = request["tools"]
    assert (tool["name"], tool["strict"], tool["parameters"]) == (TOOL, True, draft_schema())
    assert validate_draft(result.manifest, [asset.path for asset in result.assets]) == []


def test_harvest_adds_the_github_authors_on_the_model_path(repo, monkeypatch):
    """harvest() gives the model path its author lookup; the authors reach the draft."""
    monkeypatch.setattr(harvest_module, "GitHubClient", FakeGitHub(repo))
    bob = Author("bob", "Bob", "https://github.com/bob")
    monkeypatch.setattr(harvest_module, "github_authors", lambda ref: [bob])
    mock_openai(monkeypatch, draft())

    result = harvest("https://github.com/acme/Receipt_Sorter")

    contact = {"name": "Bob", "role": "GitHub contributor (@bob)", "email": None}
    assert result.manifest["contacts"] == [contact]
    assert result.manifest["links"][1] == {
        "label": "Bob (GitHub)",
        "url": "https://github.com/bob",
    }


def test_tool_schema_is_strict_and_derived_from_the_manifest():
    """The tool schema follows the Manifest and keeps only what strict tool calls accept."""
    schema = draft_schema()

    assert set(schema["properties"]) == set(Manifest.model_fields) - set(CODE_FIELDS)
    assert set(schema["$defs"]) == {"Contact", "Link", "Region", "Step", "Team"}  # only used ones
    for node in _nodes(schema):
        assert not {"default", "pattern", "maxLength", "minItems", "const", "title"} & set(node)
        if "properties" in node:
            assert node["required"] == list(node["properties"])
            assert node["additionalProperties"] is False
        if "$ref" in node:
            assert set(node) == {"$ref"}


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (GitHubError("repository or branch not found: https://github.com/acme/x"), "only public"),
        (
            httpx.HTTPStatusError(
                "rate limit",
                request=httpx.Request("GET", "https://api.github.com"),
                response=httpx.Response(
                    403, request=httpx.Request("GET", "https://api.github.com")
                ),
            ),
            "HTTP 403",
        ),
        (httpx.ConnectError("offline"), "GitHub could not be reached"),
    ],
    ids=["not-found", "rate-limit", "offline"],
)
def test_fetch_errors_become_readable_harvest_errors(monkeypatch, error, message):
    """GitHub errors, also those outside GitHubError, become HarvestError for the team."""
    monkeypatch.setattr(harvest_module, "GitHubClient", FakeGitHub(error=error))
    with pytest.raises(HarvestError, match=message):
        harvest("https://github.com/acme/x")


def github_api(contributors, users=None, accounts=None, status=200, left="59", repo=None):
    """A fake GitHub REST API: an httpx client on a mock transport, and the requests it got."""
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        """Answer like GitHub: contributors, repository, profiles and social accounts by login."""
        requests.append(request)
        if status != 200:
            return httpx.Response(status, json={"message": "API rate limit exceeded"})
        parts = request.url.path.strip("/").split("/")
        if parts[-1] == "contributors":
            body = contributors
        elif parts[0] == "repos" and len(parts) == 3:
            body = repo or {}
        elif parts[-1] == "social_accounts":
            body = (accounts or {}).get(parts[1], [])
        else:
            body = (users or {}).get(parts[1], {"login": parts[1]})
        return httpx.Response(200, json=body, headers={"x-ratelimit-remaining": left})

    transport = httpx.MockTransport(handler)
    return httpx.Client(transport=transport, base_url="https://api.github.com"), requests


def contributor(login: str, contributions: int, type_: str = "User") -> dict:
    """A contributors entry; the email must never be used."""
    return {"login": login, "type": type_, "contributions": contributions, "email": "x@example.org"}


def test_github_authors_takes_the_top_five_in_eleven_requests():
    """Normal case: the top 5 by contributions, display names, anonymous, at most 11 requests."""
    people = [contributor(f"dev{number}", 100 - number) for number in range(7)]
    profile = {"name": " Dev\nZero ", "html_url": "https://github.com/dev0", "email": "x@y.org"}
    http, requests = github_api(people[::-1], users={"dev0": profile})

    authors = github_authors(REF, http=http)

    assert [author.login for author in authors] == ["dev0", "dev1", "dev2", "dev3", "dev4"]
    assert authors[0] == Author("dev0", "Dev Zero", "https://github.com/dev0")
    assert authors[1] == Author("dev1", "dev1", "https://github.com/dev1")  # no display name
    assert len(requests) == 11
    assert requests[0].url.path == "/repos/acme/Receipt_Sorter/contributors"
    assert requests[0].url.params["per_page"] == "10"
    assert not any("authorization" in request.headers for request in requests)


def test_bots_are_dropped():
    """Contributors of type Bot and logins that end with [bot] are not authors."""
    people = [contributor("dependabot[bot]", 90), contributor("ci-helper", 80, "Bot")]
    http, _ = github_api([*people, contributor("alice", 10)])
    assert [author.login for author in github_authors(REF, http=http)] == ["alice"]


def test_only_linkedin_accounts_on_linkedin_com_are_kept():
    """Provider linkedin with a linkedin.com host is kept; other accounts are dropped."""
    accounts = {
        "alice": [
            {"provider": "twitter", "url": "https://twitter.com/alice"},
            {"provider": "linkedin", "url": "https://www.linkedin.com/in/alice"},
        ],
        "bob": [
            {"provider": "linkedin", "url": "https://linkedin.com.example.org/in/bob"},
            {"provider": "generic", "url": "https://www.linkedin.com/in/bob"},
        ],
    }
    http, _ = github_api([contributor("alice", 2), contributor("bob", 1)], accounts=accounts)
    authors = github_authors(REF, http=http)
    assert [author.linkedin for author in authors] == ["https://www.linkedin.com/in/alice", None]


def test_rate_limit_gives_a_harvest_without_authors(repo):
    """A 403 rate limit stops the lookup; the harvest still succeeds, without authors."""
    http, requests = github_api([], status=403)
    authors = functools.partial(github_authors, REF, http=http)

    result = harvest_directory(repo, REF, llm=FakeLLM(save(draft())), find_authors=authors)

    assert len(requests) == 1
    assert result.manifest["contacts"] == []
    assert validate_draft(result.manifest, [asset.path for asset in result.assets]) == []


def test_few_requests_left_skips_the_author_profiles():
    """Requests are kept for later downloads: the authors keep their login and profile URL."""
    http, requests = github_api([contributor("alice", 2), contributor("bob", 1)], left="12")
    authors = github_authors(REF, http=http)
    assert authors == [
        Author("alice", "alice", "https://github.com/alice"),
        Author("bob", "bob", "https://github.com/bob"),
    ]
    assert len(requests) == 1


def test_links_and_contacts_keep_the_repo_and_authors_within_the_caps(repo):
    """Repo link, then authors, then the model's entries, cut at the schema caps without repeats."""
    alice = Author(
        "alice", "Alice Example", "https://github.com/alice", "https://linkedin.com/in/al"
    )
    carol = Author("carol", "C" * 150, "https://github.com/carol")
    members = [{"name": f"Member {i}", "role": None, "email": None} for i in range(10)]
    team_contact = {"name": "Alice Example", "role": "Design", "email": "alice@example.org"}
    docs_links = [{"label": f"Doc {i}", "url": f"https://example.org/{i}"} for i in range(10)]
    team_link = {"label": "Alice on LinkedIn", "url": "https://linkedin.com/in/al/"}
    arguments = draft(contacts=[team_contact, *members], links=[team_link, *docs_links])
    team_page = [
        "# Team",
        "",
        "- Alice Example, design: [Alice on LinkedIn](https://linkedin.com/in/al/)",
    ]
    team_page += [f"- Member {i}" for i in range(10)]
    team_page += [f"- [Doc {i}](https://example.org/{i})" for i in range(10)]
    (repo / "docs" / "TEAM.md").write_text("\n".join(team_page) + "\n")  # the docs back them

    result = harvest_directory(
        repo, REF, llm=FakeLLM(save(arguments)), find_authors=lambda: [alice, carol]
    )

    manifest = result.manifest
    assert manifest["contacts"] == [
        {"name": "Alice Example", "role": "GitHub contributor (@alice)", "email": None},
        {"name": "C" * 100, "role": "GitHub contributor (@carol)", "email": None},
        *members[:8],
    ]
    assert manifest["links"] == [
        {"label": "GitHub", "url": "https://github.com/acme/Receipt_Sorter"},
        {"label": "Alice Example (LinkedIn)", "url": "https://linkedin.com/in/al"},
        {"label": "C" * 91 + " (GitHub)", "url": "https://github.com/carol"},
        *docs_links[:7],
    ]
    assert validate_draft(manifest, [asset.path for asset in result.assets]) == []


def test_reused_step_image_gives_one_asset(tmp_path):
    """A valid showroom.yaml may show one image in two steps; the asset comes back once."""
    folder = shutil.copytree(SAMPLE, tmp_path / "meeting-notes")
    manifest = folder / "showroom.yaml"
    text = manifest.read_text(encoding="utf-8")
    manifest.write_text(text.replace("captures/02-summary.svg", "captures/01-upload.svg"))

    result = harvest_directory(folder, REF, llm=FakeLLM())

    paths = [asset.path for asset in result.assets]
    assert len(paths) == len(set(paths))
    assert "captures/01-upload.svg" in paths and "captures/02-summary.svg" not in paths


def test_repo_without_images_gets_the_placeholder(tmp_path):
    """Captured steps need an image: without one in the docs, every step shows the placeholder."""
    (tmp_path / "README.md").write_text("# Receipt Sorter\n\nSorts receipts.\n")
    steps = [
        {
            "id": name,
            "title": name,
            "explanation": "x",
            "anchor": None,
            "image": None,
            "regions": [],
        }
        for name in ("upload", "sort", "review")
    ]

    result = harvest_directory(tmp_path, REF, llm=FakeLLM(save(draft(steps=steps))))

    asset, planet = result.assets
    assert (asset.path, planet.path) == ("placeholder.png", "preview.gif")
    assert asset.content.startswith(b"\x89PNG") and len(asset.content) <= 20_000
    assert {step["image"] for step in result.manifest["steps"]} == {"placeholder.png"}
    assert validate_draft(result.manifest, [asset.path, planet.path]) == []  # the publish check


def test_model_error_text_stays_out_of_the_log(repo, caplog):
    """Provider errors may quote keys or input: the log gets the error class only."""
    with pytest.raises(HarvestError):
        harvest_directory(repo, REF, llm=FakeLLM(RuntimeError("key sk-secret leaked")))

    assert "RuntimeError" in caplog.text
    assert "sk-secret" not in caplog.text


@pytest.mark.parametrize("flag", [None, "0", "true"])
def test_people_search_is_off_unless_the_flag_is_1(monkeypatch, flag):
    """Default and other values: no repository request, no search, no suggestion."""
    if flag is None:
        monkeypatch.delenv(people.FLAG, raising=False)
    else:
        monkeypatch.setenv(people.FLAG, flag)
    monkeypatch.setattr(people, "add_suggestions", lambda *args: pytest.fail("the search ran"))
    users = {"alice": {"name": "Alice Example"}}
    http, requests = github_api([contributor("alice", 2)], users=users)

    authors = github_authors(REF, http=http)

    assert len(requests) == 3
    assert authors == [Author("alice", "Alice Example", "https://github.com/alice")]


def test_people_search_runs_only_after_every_profile_was_read(monkeypatch):
    """Unread social accounts do not mean "no LinkedIn": with few requests left, no search."""
    monkeypatch.setenv(people.FLAG, "1")
    monkeypatch.setattr(people, "add_suggestions", lambda *args: pytest.fail("the search ran"))
    http, requests = github_api([contributor("alice", 2)], left="11")  # 2 profile requests + 10

    assert github_authors(REF, http=http) == [Author("alice", "alice", "https://github.com/alice")]
    assert len(requests) == 1


def test_people_search_adds_unconfirmed_links_after_the_github_links(repo, monkeypatch):
    """Flag on: one more request for the description; suggestions come last, marked unconfirmed."""
    monkeypatch.setenv(people.FLAG, "1")
    calls = []

    def suggest(authors: list[Author], name: str, description: str | None) -> list[Author]:
        """Record the call and suggest a LinkedIn profile for every author."""
        calls.append((name, description))
        url = "https://www.linkedin.com/in/{}"
        return [replace(author, suggested_linkedin=url.format(author.login)) for author in authors]

    monkeypatch.setattr(people, "add_suggestions", suggest)
    users = {"alice": {"name": "Alice Example", "company": "@acme", "location": "Berlin"}}
    about = {"description": "Sorts receipts"}
    http, requests = github_api([contributor("alice", 2)], users=users, repo=about)

    authors = github_authors(REF, http=http)

    assert requests[-1].url.path == "/repos/acme/Receipt_Sorter"
    assert calls == [("Receipt_Sorter", "Sorts receipts")]
    assert (authors[0].company, authors[0].location) == ("@acme", "Berlin")
    carol = Author("carol", "C" * 150, "https://github.com/carol")
    carol = replace(carol, suggested_linkedin="https://www.linkedin.com/in/carol")
    llm = FakeLLM(save(draft()))
    result = harvest_directory(repo, REF, llm=llm, find_authors=lambda: [*authors, carol])

    assert result.manifest["links"][1:] == [
        {"label": "Alice Example (GitHub)", "url": "https://github.com/alice"},
        {"label": "C" * 91 + " (GitHub)", "url": "https://github.com/carol"},
        {"label": "Docs", "url": "https://example.org/docs"},
        {
            "label": "Alice Example (LinkedIn, unconfirmed)",
            "url": "https://www.linkedin.com/in/alice",
        },
        {
            "label": "C" * 76 + " (LinkedIn, unconfirmed)",
            "url": "https://www.linkedin.com/in/carol",
        },
    ]
    assert validate_draft(result.manifest, [asset.path for asset in result.assets]) == []


def test_people_search_without_an_api_key_keeps_the_authors(monkeypatch, caplog):
    """Flag on but no OpenAI key: the authors come back without suggestions, and no error."""
    monkeypatch.setenv(people.FLAG, "1")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(people, "openai_api_key", lambda: None)  # no backend/.env key
    http, _ = github_api([contributor("alice", 2)], users={"alice": {"name": "Alice Example"}})

    authors = github_authors(REF, http=http)

    assert [(author.login, author.suggested_linkedin) for author in authors] == [("alice", None)]
    assert "OpenAIError" in caplog.text


def mock_openai(monkeypatch, arguments: dict) -> list:
    """Point the default OpenAI client at a mock that calls the tool with ``arguments``.

    :returns: The request bodies that the mock receives.
    """
    function_call = {
        "type": "function_call",
        "id": "fc_1",
        "call_id": "call_1",
        "name": TOOL,
        "arguments": json.dumps(arguments),
        "status": "completed",
    }
    body = sse({"type": "response.completed", "response": {"id": "r1", "output": [function_call]}})
    requests = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        """Record the request body and answer with the scripted stream."""
        requests.append(json.loads(request.content))
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=body)

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    sdk = functools.partial(AsyncOpenAI, api_key="test-key", http_client=http)
    monkeypatch.setattr(harvest_module, "AsyncOpenAI", sdk)
    return requests


def sse(*events: dict) -> bytes:
    """Encode Responses API stream events as a server-sent event body."""
    return b"".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n".encode() for e in events)


def _nodes(node: dict):
    """Yield every schema node below and including ``node``."""
    yield node
    for key in ("properties", "$defs"):
        for child in node.get(key, {}).values():
            yield from _nodes(child)
    for child in [node.get("items"), *node.get("anyOf", [])]:
        if child:
            yield from _nodes(child)


def test_image_links_that_the_file_system_rejects_are_skipped(repo):
    """A null byte or an overlong name in an image link does not stop the harvest."""
    readme = repo / "README.md"
    bad_links = "![Null](docs/a%00b.png) ![Long](" + "x" * 300 + ".png)"
    readme.write_text(readme.read_text() + bad_links + "\n")

    result = harvest_directory(repo, REF, llm=FakeLLM(save(draft())))

    assert sorted(asset.path for asset in result.assets) == [
        "docs/review.jpg",
        "docs/upload.png",
        "preview.gif",
    ]


def prompt_of(llm: FakeLLM) -> str:
    """The user message of the first model call."""
    return llm.calls[0]["transcript"][1]["content"]


def test_large_showroom_yaml_is_not_parsed(repo, monkeypatch):
    """A showroom.yaml over 64 KB is not handed to the loader; the Markdown path runs."""
    (repo / "showroom.yaml").write_text("# padding\n" * 7_000)  # 70 KB of comments
    parsed = []
    extract = harvest_module.extract_from_directory
    monkeypatch.setattr(
        harvest_module,
        "extract_from_directory",
        lambda folder: parsed.append(folder) or extract(folder),
    )
    llm = FakeLLM(save(draft()))

    harvest_directory(repo, REF, llm=llm)

    assert parsed == []
    assert "larger than 64 KB" in prompt_of(llm)


def test_invalid_showroom_yaml_gives_a_short_note(repo):
    """Thousands of validation errors become at most 10 lines in the prompt."""
    (repo / "showroom.yaml").write_text("".join(f"key{i}: 1\n" for i in range(2_000)))
    llm = FakeLLM(save(draft()))

    harvest_directory(repo, REF, llm=llm)

    prompt = prompt_of(llm)
    assert "key9: Extra inputs are not permitted" not in prompt
    assert "key1999: Extra inputs are not permitted" not in prompt
    assert "more problems" in prompt


def test_showroom_yaml_that_is_not_utf8_goes_to_the_markdown_path(repo):
    """A showroom.yaml in another encoding does not stop the harvest."""
    (repo / "showroom.yaml").write_bytes(b"name: Caf\xe9\n")
    llm = FakeLLM(save(draft()))

    harvest_directory(repo, REF, llm=llm)

    assert "not UTF-8 text" in prompt_of(llm)


def test_showroom_yaml_with_aliases_is_not_expanded(repo):
    """YAML aliases can grow a small file into a huge manifest, so it is not parsed."""
    (repo / "showroom.yaml").write_text(
        "id: receipt-sorter\nname: Receipt Sorter\n"
        "one_liner: &pitch Sorts receipts into folders.\nproblem: *pitch\n"
        "audience: [Accountants]\nteam: {name: Acme}\ndemo: {mode: captured}\nsteps:\n"
        "  - {id: upload, title: Upload, explanation: Upload it., image: docs/upload.png}\n"
        "  - {id: review, title: Review, explanation: Review it., image: docs/review.jpg}\n"
        "  - {id: sort, title: Sort, explanation: Sort it., image: docs/upload.png}\n"
        "limits: [No handwriting yet.]\n"
    )
    llm = FakeLLM(save(draft()))

    harvest_directory(repo, REF, llm=llm)

    assert "aliases" in prompt_of(llm)


def add_big_diagrams(folder: Path, count: int = 6) -> None:
    """Markdown files with one Mermaid diagram of about 900 KB each (the file limit is 1 MB)."""
    for i in range(count):
        flow = "A-->B\n" * 150_000
        (folder / f"flow{i}.md").write_text(f"# Flow {i}\n\n```mermaid\ngraph TD\n{flow}```\n")


@pytest.mark.parametrize("path", ["markdown", "showroom.yaml"])
def test_submission_response_stays_within_the_byte_budget(client, repo, tmp_path, path):
    """Six large diagrams no longer push the response over Vercel's 4.5 MB, on both paths."""
    folder = repo if path == "markdown" else shutil.copytree(SAMPLE, tmp_path / "sample")
    add_big_diagrams(folder)
    client.app.state.harvester = lambda url: harvest_directory(
        folder, REF, llm=FakeLLM(save(draft()))
    )

    response = client.post("/api/submissions", json={"github_url": REF.canonical_url})

    assert response.status_code == 201
    assert len(response.content) <= 3_100_000
    body = response.json()
    assert body["documents"][0]["kind"] == "readme"
    assert 0 < len(body["diagrams"]) < 6


def test_a_readme_too_large_for_the_budget_is_cut(client, tmp_path):
    """Escaped control characters can make a 1 MB README larger than the whole budget."""
    folder = shutil.copytree(SAMPLE, tmp_path / "sample")
    (folder / "README.md").write_text("\x01" * 900_000)  # 6 bytes each as JSON
    client.app.state.harvester = lambda url: harvest_directory(folder, REF)

    response = client.post("/api/submissions", json={"github_url": REF.canonical_url})

    assert len(response.content) <= 3_100_000
    (readme,) = [doc for doc in response.json()["documents"] if doc["kind"] == "readme"]
    assert readme["content"].endswith("[truncated]")


@pytest.mark.parametrize("path", ["markdown", "showroom.yaml"])
def test_draft_gets_the_procedural_preview(repo, tmp_path, path):
    """Without a preview of its own, the draft shows the planet of showroom.agent.preview."""
    if path == "markdown":
        folder, llm = repo, FakeLLM(save(draft()))
    else:
        folder, llm = shutil.copytree(SAMPLE, tmp_path / "sample"), None
        manifest_file = folder / "showroom.yaml"
        manifest_file.write_text(manifest_file.read_text().replace("preview: assets/", "# "))

    result = harvest_directory(folder, REF, llm=llm)

    assert result.manifest["preview"] == "preview.gif"
    (gif,) = [asset for asset in result.assets if asset.path == "preview.gif"]
    assert (gif.media_type, gif.content) == ("image/gif", FAKE_PREVIEW.gif)
    assert validate_draft(result.manifest, [asset.path for asset in result.assets]) == []


def test_team_preview_is_kept():
    """A showroom.yaml with a preview keeps it; no planet is added."""
    result = harvest_directory(SAMPLE, REF)

    assert result.manifest["preview"] == "assets/preview.gif"
    assert "preview.gif" not in [asset.path for asset in result.assets]


@pytest.mark.parametrize(
    "planet",
    [RuntimeError("no font"), FAKE_PREVIEW.model_copy(update={"gif": b"G" * 300_001})],
    ids=["error", "too large"],
)
def test_draft_without_a_usable_preview_stays_valid(repo, monkeypatch, planet):
    """A failing or too large planet leaves the draft without a preview."""

    def make_planet(*args, **kwargs):
        if isinstance(planet, Exception):
            raise planet
        return planet

    monkeypatch.setattr(harvest_module, "procedural_preview", make_planet)

    result = harvest_directory(repo, REF, llm=FakeLLM(save(draft())))

    assert not result.manifest.get("preview")
    assert "preview.gif" not in [asset.path for asset in result.assets]
    assert validate_draft(result.manifest, [asset.path for asset in result.assets]) == []


def test_repo_image_at_the_preview_path_is_kept(repo):
    """The planet never replaces an image of the repository that has the same path."""
    (repo / "preview.gif").write_bytes(b"GIF89a team image")
    readme = repo / "README.md"
    readme.write_text(readme.read_text() + "![Team](preview.gif)\n")

    result = harvest_directory(repo, REF, llm=FakeLLM(save(draft())))

    (gif,) = [asset for asset in result.assets if asset.path == "preview.gif"]
    assert gif.content == b"GIF89a team image"
    assert not result.manifest.get("preview")


def test_no_model_call_starts_after_the_deadline(repo):
    """A slow download can use up the time: then the model is not called at all."""
    llm = FakeLLM(save(draft()))

    with pytest.raises(HarvestError, match="no time was left"):
        harvest_directory(repo, REF, llm=llm, deadline=time.monotonic() - 1)

    assert llm.calls == []


def test_model_call_gets_only_the_time_left(repo, monkeypatch):
    """The first call ends at the deadline, not a full model timeout later."""
    monkeypatch.setattr(harvest_module, "LLM_TIMEOUT_S", 5.0)
    start = time.monotonic()

    with pytest.raises(HarvestError, match="did not answer in time"):
        harvest_directory(repo, REF, llm=FakeLLM(HANG), deadline=start + 0.5)

    assert time.monotonic() - start < 3


def test_authors_are_skipped_when_a_model_call_would_not_fit_after_them(repo):
    """The author lookup (up to 20 s) runs only if a full model call still fits after it."""
    looked_up = []

    def find_authors():
        looked_up.append(True)
        return []

    harvest_directory(
        repo,
        REF,
        llm=FakeLLM(save(draft())),
        deadline=time.monotonic() + 60,
        find_authors=find_authors,
    )

    assert looked_up == []


def test_preview_is_skipped_when_time_is_short(repo):
    """The planet is decoration: it is not drawn when less than PREVIEW_S is left."""
    deadline = time.monotonic() + 5

    result = harvest_directory(repo, REF, llm=FakeLLM(save(draft())), deadline=deadline)

    assert not result.manifest.get("preview")


def test_draft_without_an_audience_says_not_documented_yet(repo):
    """The schema needs one audience item: an empty audience becomes "Not documented yet"."""
    llm = FakeLLM(save(draft(audience=[])), save(draft(audience=[])))

    result = harvest_directory(repo, REF, llm=llm)

    assert result.manifest["audience"] == ["Not documented yet"]
    assert validate_draft(result.manifest, [asset.path for asset in result.assets]) == []
    assert len(llm.calls) == 1  # no repair call for it


def test_claims_without_evidence_never_reach_the_draft(repo):
    """Repo text steers the model to an integration that the docs lack: a real quote does not
    carry it into the draft, in any field. Claims that their quotes state stay."""
    real = "Sorts receipts into folders."
    steps = draft()["steps"]
    steps[2] = steps[2] | {"title": "Sync", "explanation": "Sync the folders to SAP."}
    arguments = draft(
        one_liner=claim("Sorts receipts into folders and syncs them to SAP.", real),
        problem=claim("Receipts pile up.", "receipts pile up in every office"),  # not in the docs
        goal=claim("Replace SAP Concur.", real),
        audience=[
            claim("Accountants", "accountants lose hours sorting them"),
            claim("SAP admins", real),
        ],
        limits=[
            claim("Handwriting is not supported yet.", "Handwriting is not supported yet."),
            claim("Needs SAP 4.0.", real),
        ],
        learnings=[claim("SAP is hard.", real)],
        challenges=[  # a name at a sentence start or after a colon
            claim("Slack alerts are included.", real),
            claim("Sorts receipts into folders. Slack alerts included.", real),
            claim("Works with: Slack", real),
        ],
        steps=steps,
        links=[{"label": "SAP connector", "url": "https://sap.example.com"}],
        contacts=[{"name": "SAP Support", "role": None, "email": None}],
    )

    result = harvest_directory(repo, REF, llm=FakeLLM(save(arguments), save(arguments)))

    manifest = result.manifest
    assert "SAP" not in json.dumps(manifest) and "Slack" not in json.dumps(manifest)
    assert '"quote"' not in json.dumps(manifest)
    assert manifest["one_liner"] == manifest["problem"] == "Not documented yet"
    assert manifest["goal"] is None
    assert manifest["audience"] == ["Accountants"]
    assert manifest["limits"] == ["Handwriting is not supported yet."]
    assert manifest["learnings"] == manifest["challenges"] == []
    assert manifest["steps"][2]["explanation"] == "Not documented yet"
    assert validate_draft(manifest, [asset.path for asset in result.assets]) == []


def test_quotes_may_leave_out_link_targets_and_markup(repo):
    """Models quote the text of a Markdown link without its URL, and drop marks like _x_."""
    guide = (
        "# Guide\n\nSubmit [a Pull Request](https://example.org/pr) to the _original_ project.\n"
    )
    (repo / "docs" / "GUIDE.md").write_text(guide)
    quote = "Submit a Pull Request to the original project"
    raw = "Submit [a Pull Request](https://example.org/pr) to the _original_ project"
    arguments = draft(
        goal=claim("Submit a Pull Request.", quote),
        challenges=[claim("The Pull Request flow.", raw)],  # Markdown as written
    )

    result = harvest_directory(repo, REF, llm=FakeLLM(save(arguments)))

    assert result.manifest["goal"] == "Submit a Pull Request."
    assert result.manifest["challenges"] == ["The Pull Request flow."]


def test_long_runs_in_headings_do_not_stall_the_harvest(tmp_path, monkeypatch):
    """Ben's HEADING regex backtracks on long runs of blanks (2,000 take 15 s) or '#': the
    download is defused before any extractor reads it."""
    repo = shutil.copytree(SAMPLE, tmp_path / "repo")
    readme = repo / "README.md"
    readme.write_text(readme.read_text() + "\n# a" + " " * 1_500 + "b\n" + "#" * 3_000 + " x\n")
    monkeypatch.setattr(harvest_module, "GitHubClient", FakeGitHub(repo))
    start = time.monotonic()

    result = harvest("https://github.com/acme/meeting-notes")

    assert time.monotonic() - start < 2
    assert result.manifest["id"] == "meeting-notes"


def test_a_claim_may_start_with_a_pronoun_that_the_docs_lack(repo):
    """Words like "They" or "This" start many sentences and are never names."""
    quote = "accountants lose hours sorting them"
    arguments = draft(problem=claim("They lose hours sorting receipts.", quote))

    result = harvest_directory(repo, REF, llm=FakeLLM(save(arguments)))

    assert result.manifest["problem"] == "They lose hours sorting receipts."


def test_authors_with_the_people_search_need_its_time_too(repo, monkeypatch):
    """With HARVEST_PEOPLE_SEARCH the lookup can take 25 s more before the model call."""
    monkeypatch.setattr(people, "enabled", lambda: True)
    looked_up = []

    harvest_directory(
        repo,
        REF,
        llm=FakeLLM(save(draft())),
        deadline=time.monotonic() + 80,  # enough for 20 s + 45 s, not for 25 s more
        find_authors=lambda: looked_up.append(True) or [],
    )

    assert looked_up == []
