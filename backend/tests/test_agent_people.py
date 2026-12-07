"""Offline tests for the people search (LinkedIn suggestions): scripted searches, no network."""

import asyncio
import json
import logging
import math
import random
import re
import time

import httpx2
import pytest
from openai import AsyncOpenAI

from showroom.agent import people
from showroom.agent.harvest import Author
from showroom.agent.people import (
    MAX_SEARCHES,
    Citation,
    Found,
    Line,
    OpenAISearch,
    Person,
    Repo,
    add_suggestions,
    bradley_terry,
    find_linkedin,
    profile_url,
)

JANE = Person(
    "jdoe42", "Jane Doe", "@acme-corp", "Munich, Germany", "https://janedoe.dev", "AI tools"
)
REPO = Repo("Receipt_Sorter", "Sorts receipts with AI")
JANE_URL = "https://www.linkedin.com/in/jane-doe-1a2b"
OTHER_URL = "https://www.linkedin.com/in/jane-doe-9z8y"
TITLE = "Jane Doe - Engineer - Acme Corp | LinkedIn"


def profile(
    url: str = JANE_URL, title: str = TITLE, text: str = "engineer at Acme in Munich"
) -> Line:
    """A line about a LinkedIn search result that cites the profile itself."""
    return Line(f"{url}: Jane Doe, {text}", (Citation(f"{url}?utm_source=openai", title),))


def site(url: str = JANE_URL) -> Line:
    """A corroboration line: Jane's own website names the profile."""
    return Line(
        f"{url} is linked from janedoe.dev", (Citation("https://janedoe.dev/about", "About"),)
    )


def found(*lines: Line, searches: int = 1) -> Found:
    """One search answer."""
    return Found(list(lines), searches)


class Greedy:
    """A stand-in for the RNG that makes the path deterministic: each Beta draw is its mean."""

    def betavariate(self, alpha: float, beta: float) -> float:
        """The mean of Beta(alpha, beta)."""
        return alpha / (alpha + beta)


class Clock:
    """A fake monotonic clock; each fake search moves it 10 s on."""

    now = 0.0

    def __call__(self) -> float:
        """The current fake time."""
        return self.now


class FakeSearch:
    """A scripted search client: wider answers in order, deeper answers per profile, one judge.

    :param wider: Answers of the linkedin.com searches, in order; then empty answers.
    :param deeper: Answers of the corroboration searches per profile URL, in order.
    :param prefer: The profile that the judge prefers in each pair; else every verdict is unclear.
    :param clock: A :class:`Clock` that each search moves 10 s on.
    """

    def __init__(self, wider=(), deeper=None, prefer=None, clock=None):
        self.wider, self.deeper, self.prefer, self.clock = list(wider), deeper or {}, prefer, clock
        self.calls: list[tuple[str, bool]] = []
        self.judged: list[str] = []

    async def search(self, request: str, *, linkedin_only: bool) -> Found:
        """Record the request and return the next scripted answer."""
        self.calls.append((request, linkedin_only))
        if self.clock:
            self.clock.now += 10
        if linkedin_only:
            return self.wider.pop(0) if self.wider else found()
        url = next((url for url in self.deeper if url in request), None)
        return self.deeper[url].pop(0) if url and self.deeper[url] else found()

    async def judge(self, request: str) -> str:
        """Answer every listed pair: the preferred profile wins, else the verdict is unclear."""
        self.judged.append(request)
        urls = dict(re.findall(r"^(C\d+): (\S+)", request, re.MULTILINE))
        verdicts = []
        for pair, first, second in re.findall(r"^Pair (\d+): (C\d+) vs (C\d+)$", request, re.M):
            winner = {urls[first]: "first", urls[second]: "second"}.get(self.prefer, "unclear")
            verdicts.append({"pair": int(pair), "winner": winner})
        return json.dumps({"verdicts": verdicts})


def run(client: FakeSearch, rng=None, clock=time.monotonic, person: Person = JANE):
    """Search ``person`` with the full time budget."""
    deadline = clock() + people.BUDGET_S
    search = find_linkedin(
        person, REPO, client, deadline=deadline, rng=rng or Greedy(), clock=clock
    )
    return asyncio.run(search)


def test_bradley_terry_gives_the_expected_order_and_win_probability():
    """Known results: the closed-form win probability with the prior, and a total order."""
    expected = (2 + people.PRIOR_WINS) / (2 + 2 * people.PRIOR_WINS)
    two = bradley_terry([[0, 2], [0, 0]])  # A beat B in both orders
    assert two[0] / sum(two) == pytest.approx(expected)
    three = bradley_terry([[0, 2, 2], [0, 0, 1], [0, 1, 0]])  # B and C split their pair
    assert three[1] == pytest.approx(three[2])
    assert three[0] / (three[0] + three[1]) == pytest.approx(expected)
    four = bradley_terry([[0, 2, 2, 2], [0, 0, 2, 2], [0, 0, 0, 2], [0, 0, 0, 0]])
    assert sorted(range(4), key=lambda i: -four[i]) == [0, 1, 2, 3]
    assert all(math.isfinite(strength) and strength > 0 for strength in four)


@pytest.mark.parametrize("count", [2, 3, 4, 5])
def test_only_a_unanimous_judge_clears_the_threshold(count):
    """With the prior, a unanimous judge lets up to 5 candidates pass; half a verdict does not."""
    wins = [[2.0 if i < j else 0.0 for j in range(count)] for i in range(count)]
    strengths = bradley_terry(wins)
    assert strengths[0] / (strengths[0] + strengths[1]) >= people.MIN_WIN_PROBABILITY + 0.05
    wins[0][1], wins[1][0] = 1.5, 0.5  # the top won one order; the other order was unclear
    strengths = bradley_terry(wins)
    assert strengths[0] / (strengths[0] + strengths[1]) < people.MIN_WIN_PROBABILITY - 0.01


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://de.linkedin.com/in/Jane-Doe-1A2B/?utm_source=openai", JANE_URL),
        ("http://linkedin.com/in/jane-doe-1a2b", JANE_URL),
        ("https://www.linkedin.com/in/jane-doe-1a2b/details/experience", None),
        ("https://www.linkedin.com/company/acme", None),
        ("https://linkedin.com.example.org/in/jane-doe-1a2b", None),
        ("ftp://www.linkedin.com/in/jane-doe-1a2b", None),
    ],
)
def test_only_linkedin_profile_urls_are_accepted(url, expected):
    """Profiles on linkedin.com only, as https://www.linkedin.com/in/<slug>."""
    assert profile_url(url) == expected


@pytest.mark.parametrize("seed", range(5))
def test_search_stops_at_the_search_budget(seed):
    """Candidates with one signal never pass: the loop ends after MAX_SEARCHES searches."""
    weak = [
        found(
            profile(f"https://www.linkedin.com/in/jane-doe-{n}", "Jane Doe | LinkedIn", "at Acme")
        )
        for n in range(10)
    ]
    client = FakeSearch(weak)
    result = run(client, random.Random(seed))
    assert len(client.calls) == MAX_SEARCHES
    assert (result.code, result.url, result.searches) == ("no_match", None, MAX_SEARCHES)


def test_each_web_search_call_counts_against_the_budget():
    """A response that ran 3 searches uses 3 of the 6."""
    client = FakeSearch([found(searches=3), found(searches=3)])
    result = run(client)
    assert (len(client.calls), result.searches) == (2, MAX_SEARCHES)


@pytest.mark.parametrize("rng", [Greedy(), *(random.Random(seed) for seed in range(5))])
def test_search_stops_early_once_a_corroborated_candidate_passes(rng):
    """Two signals from the first hit are not enough: the stop comes right after corroboration."""
    client = FakeSearch([found(profile())], {JANE_URL: [found(site())]})
    result = run(client, rng)
    assert (result.code, result.url) == ("accepted", JANE_URL)
    assert {signal.kind for signal in result.signals} == {"company", "location", "github"}
    assert [linkedin_only for _, linkedin_only in client.calls].count(False) == 1
    assert client.calls[-1][1] is False  # no search after the corroboration that passed
    if isinstance(rng, Greedy):
        assert len(client.calls) == 3


def test_search_goes_wider_while_no_candidate_exists():
    """Without candidates every search is a new query variant; then the search ends."""
    client = FakeSearch()
    result = run(client, random.Random(0))
    assert all(linkedin_only for _, linkedin_only in client.calls)
    queries = [request.rsplit("Search query: ", 1)[1] for request, _ in client.calls]
    assert len(queries) == len(set(queries)) == 5
    assert (result.code, result.url) == ("no_candidate", None)


def test_search_stops_when_the_time_budget_is_used():
    """10 s per search: the last 5 s of the 25 s stay free for a judge call."""
    clock = Clock()
    client = FakeSearch(clock=clock)
    result = run(client, clock=clock)
    assert (len(client.calls), result.code, result.url) == (2, "timeout", None)


def test_a_linkedin_url_without_a_citation_is_never_a_candidate():
    """A profile URL that only the model's text names is dropped, whatever the line says."""
    text = f"Jane Doe {JANE_URL}, Acme, Munich, github.com/jdoe42"
    client = FakeSearch([found(Line(text, (Citation("https://example.org/team", "Team"),)))])
    result = run(client)
    assert (result.code, result.url) == ("no_candidate", None)
    assert all(linkedin_only for _, linkedin_only in client.calls)


@pytest.mark.parametrize(
    "hit",
    [
        profile(title="Jane Doe | LinkedIn", text="open to work"),  # the name only
        profile("https://www.linkedin.com/in/jdoe-77", "John Doe - Engineer - Acme | LinkedIn"),
    ],
)
def test_a_candidate_with_only_the_name_or_another_name_is_rejected(hit):
    """The name must match, and at least 2 signals that are not the name."""
    other = "https://www.linkedin.com/in/jdoe-77"
    client = FakeSearch([found(hit)], {other: [found(site(other))]})
    result = run(client)
    assert (result.code, result.url) == ("no_match", None)
    assert not client.judged


@pytest.mark.parametrize(
    ("prefer", "code", "url"), [(None, "ambiguous", None), (JANE_URL, "accepted", JANE_URL)]
)
def test_two_passing_candidates_need_a_clear_bradley_terry_margin(prefer, code, url):
    """One judge call over both orders of the pair; an unclear judge gives no suggestion."""
    deeper = {link: [found(site(link))] for link in (JANE_URL, OTHER_URL)}
    client = FakeSearch([found(profile(JANE_URL), profile(OTHER_URL))], deeper, prefer)
    result = run(client)
    assert (result.code, result.url) == (code, url)
    (request,) = client.judged
    assert len(re.findall(r"^Pair \d+: C\d+ vs C\d+$", request, re.MULTILINE)) == 2
    if prefer:
        assert result.win_probability >= people.MIN_WIN_PROBABILITY
    else:
        assert result.win_probability == pytest.approx(0.5)


def test_openai_search_sends_one_cited_web_search_and_keeps_only_cited_urls(monkeypatch):
    """Over the real SDK: the web_search request, and lines from url_citation annotations only."""
    text = f"{JANE_URL}: Jane Doe, Acme ([linkedin.com]({JANE_URL}))\nUncited: {OTHER_URL}"
    start = text.index("([linkedin")
    citation = {"type": "url_citation", "start_index": start, "end_index": start + 30}
    citation |= {"url": f"{JANE_URL}?utm_source=openai", "title": TITLE}
    message = {"type": "message", "id": "msg_1", "role": "assistant", "status": "completed"}
    message["content"] = [{"type": "output_text", "text": text, "annotations": [citation]}]
    call = {"type": "web_search_call", "id": "ws_1", "status": "completed"}
    call["action"] = {"type": "search", "query": "Jane Doe"}
    body = {
        "id": "resp_1",
        "object": "response",
        "created_at": 0,
        "model": "m",
        "status": "completed",
    }
    body["output"] = [call, message]
    requests = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        """Record the request body and answer with the scripted response."""
        requests.append(json.loads(request.content))
        return httpx2.Response(200, json=body)

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    monkeypatch.delenv("OPENAI_PEOPLE_MODEL", raising=False)
    client = OpenAISearch(AsyncOpenAI(api_key="test-key", http_client=http))

    answer = asyncio.run(client.search("Search query: Jane Doe", linkedin_only=True))

    (sent,) = requests
    assert sent["model"] == people.DEFAULT_MODEL
    tool = {"type": "web_search", "search_context_size": "low", "external_web_access": False}
    assert sent["tools"] == [tool | {"filters": {"allowed_domains": ["linkedin.com"]}}]
    assert (sent["tool_choice"], sent["max_tool_calls"]) == ("required", 1)
    assert answer.searches == 1
    assert [line.citations for line in answer.lines] == [(Citation(citation["url"], TITLE),)]


def test_search_requests_carry_no_email_or_phone_number():
    """GitHub profile text can hold contact details; they never reach the web search."""
    person = Person("jdoe42", "Jane Doe", bio="Mail jane@example.org or call +49 89 1234 5678")
    client = FakeSearch()

    run(client, person=person)

    requests = "\n".join(request for request, _ in client.calls)
    assert client.calls and "Jane Doe" in requests
    assert "jane@example.org" not in requests and "1234 5678" not in requests


def test_add_suggestions_skips_linked_authors_and_logs_only_codes(caplog):
    """Authors with a LinkedIn on GitHub are not searched; the log has no names or URLs."""
    jane = Author("jdoe42", "Jane Doe", "https://github.com/jdoe42", company="@acme-corp")
    jane = Author(**vars(jane) | {"location": "Munich, Germany", "blog": "https://janedoe.dev"})
    bob = Author("bob", "Bob Builder", "https://github.com/bob", "https://linkedin.com/in/bob")
    client = FakeSearch([found(profile())], {JANE_URL: [found(site())]})

    with caplog.at_level(logging.DEBUG, logger=people.__name__):
        authors = add_suggestions([jane, bob], REPO.name, REPO.description, client=client)

    assert [author.suggested_linkedin for author in authors] == [JANE_URL, None]
    assert not any("Bob" in request for request, _ in client.calls)
    assert "accepted" in caplog.text
    assert not re.search(r"jane|jdoe|bob|linkedin|acme|munich|receipt", caplog.text, re.I)


def test_add_suggestions_without_an_api_key_changes_nothing(monkeypatch, caplog):
    """No key: the authors come back unchanged, and the log names only the error type."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(people, "openai_api_key", lambda: None)  # no backend/.env key
    jane = Author("jdoe42", "Jane Doe", "https://github.com/jdoe42")
    assert add_suggestions([jane], REPO.name, None) == [jane]
    assert "OpenAIError" in caplog.text
