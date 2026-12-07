"""Offline tests for the agent's embedder and Semvec visitor memory."""

import hashlib
import json
from dataclasses import replace
from datetime import datetime
from itertools import pairwise

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from semvec.compliance.certificates import DeletionCertificate, verify_certificate

from showroom import store
from showroom.agent import LiteralFact, OpenAIEmbedder, StoreMemoryStorage, VisitorMemory
from showroom.agent.memory import stored_turns
from showroom.db import connect


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Keep real API and signing keys from the environment out of every test.

    :param monkeypatch: pytest fixture that restores the environment afterwards.
    """
    for name in (
        "OPENAI_API_KEY",
        "SEMVEC_COMPLIANCE_PRIVKEY_PEM",
        "SEMVEC_COMPLIANCE_PRIVKEY_FILE",
    ):
        monkeypatch.delenv(name, raising=False)


def mock_embedder(handler, **kwargs) -> OpenAIEmbedder:
    """Return an :class:`OpenAIEmbedder` whose requests go to ``handler`` instead of the network.

    :param handler: Function from :class:`httpx.Request` to :class:`httpx.Response`.
    :param kwargs: Constructor arguments.
    :returns: The embedder.
    """
    return OpenAIEmbedder(transport=httpx.MockTransport(handler), **kwargs)


def test_openai_embedder_request_and_vector(monkeypatch):
    """The request follows the OpenAI embeddings API; the key comes from OPENAI_API_KEY."""
    monkeypatch.setenv("OPENAI_API_KEY", "env-test-key")
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"data": [{"embedding": [0.5, -1, 0]}]})

    assert mock_embedder(handler, dimension=3).embed("Does it work with SAP?") == [0.5, -1.0, 0.0]
    (request,) = requests
    assert str(request.url) == "https://api.openai.com/v1/embeddings"
    assert request.headers["Authorization"] == "Bearer env-test-key"
    body = {"model": "text-embedding-3-small", "input": "Does it work with SAP?", "dimensions": 3}
    assert json.loads(request.content) == body


@pytest.mark.parametrize("api_key", [None, "", "  "])
def test_openai_embedder_requires_api_key(api_key):
    """Without a usable key the constructor fails before any request."""
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        OpenAIEmbedder(api_key)


@pytest.mark.parametrize("status", [401, 500])
def test_openai_embedder_raises_on_http_error(status):
    """A non-2xx answer raises instead of returning a vector."""
    embedder = mock_embedder(lambda request: httpx.Response(status, json={}), api_key="test-key")
    with pytest.raises(httpx.HTTPStatusError):
        embedder.embed("hello")


@pytest.mark.parametrize(
    "content",
    [
        b'{"data": []}',
        b'{"data": [{"embedding": [1.0, 2.0]}]}',
        b'{"data": [{"embedding": "123"}]}',
        b'{"data": [{"embedding": ["NaN", 1.0, 2.0]}]}',
        b'{"data": [{"embedding": [true, 1.0, 2.0]}]}',
        b'{"data": [{"embedding": [Infinity, 1.0, 2.0]}]}',
        b'{"data": [{"embedding": [NaN, 1.0, 2.0]}]}',
        b'{"data": [{"embedding": [1' + b"0" * 400 + b", 1.0, 2.0]}]}",
    ],
    ids=["no-vector", "short", "string", "nan-string", "bool", "infinity", "nan", "huge-int"],
)
def test_openai_embedder_rejects_malformed_response(content):
    """A 2xx answer without a list of 3 finite numbers raises ValueError.

    :param content: Raw response body; Python's JSON parser also reads ``NaN`` and ``Infinity``.
    """
    embedder = mock_embedder(
        lambda request: httpx.Response(200, content=content), api_key="k", dimension=3
    )
    with pytest.raises(ValueError, match="malformed embeddings response"):
        embedder.embed("hello")


# A realistic showroom visit; the user message in turn 3 contains special-token text.
VISIT = [
    ("user", "Hi! I run the finance team of a mid-sized retailer. What does Invoice AI do?"),
    ("assistant", "It extracts line items from PDF invoices and flags unusual amounts."),
    ("user", "Does it work with SAP? We book everything in SAP S/4HANA. <|endoftext|>"),
    ("assistant", "Not yet: there is no ERP integration, the export is CSV only."),
    ("user", "We get about 3,000 invoices a month, mostly German, some Polish."),
    ("assistant", "German and English invoices work. Polish invoices are not supported yet."),
    ("user", "What about handwritten invoices? Some small suppliers still send those."),
    ("assistant", "Handwritten invoices are not supported; it reads printed PDFs only."),
    ("user", "How are anomalies found? Rules or machine learning?"),
    ("assistant", "Each amount is compared with past invoices of the same supplier."),
    ("user", "Can we talk about a pilot? Our budget is about 50,000 EUR this year."),
    ("assistant", "Yes, I can send a summary to Team Ledger, including your SAP question."),
    ("user", "Who uses it today? Is it already live at another company?"),
    ("assistant", "It is a prototype, not a product. Nobody uses it in production yet."),
    ("user", "Thanks. Please note that I prefer email over phone calls."),
    ("assistant", "Noted. The team will contact you by email about the pilot."),
]


class HashEmbedder:
    """Deterministic offline embedder: a hashed bag of words, so shared words give close vectors.

    :ivar dimension: Vector length.
    """

    dimension = 64

    def embed(self, text: str) -> list[float]:
        """Hash each word into a signed bucket, then normalize.

        :param text: Text to embed.
        :returns: Unit vector of :attr:`dimension` floats.
        :raises ValueError: If ``text`` is blank.
        """
        if not text.strip():
            raise ValueError("empty input")  # the OpenAI API rejects it, too
        vector = [0.0] * self.dimension
        for word in text.lower().split():
            digest = hashlib.sha256(word.encode()).digest()
            vector[digest[0] % self.dimension] += 1.0 if digest[1] % 2 else -1.0
        norm = sum(x * x for x in vector) ** 0.5 or 1.0
        return [x / norm for x in vector]


@pytest.fixture
def conn(tmp_path):
    """Yield a new SQLite database with the showroom schema.

    :param tmp_path: pytest temporary directory.
    :returns: Open connection, closed after the test.
    """
    conn = connect(None, tmp_path / "showroom.sqlite3")
    conn.init_schema()
    yield conn
    conn.close()


def new_memory(conn, **kwargs) -> VisitorMemory:
    """Return a new :class:`VisitorMemory` on ``conn``, as each request would build it.

    :param conn: Database connection.
    :param kwargs: Further constructor arguments.
    :returns: The memory.
    """
    return VisitorMemory(StoreMemoryStorage(conn), HashEmbedder(), **kwargs)


def test_turns_persist_across_instances(conn):
    """Each turn is saved as a semvec-v1 envelope that a new instance reads back."""
    visitor_id = store.create_visitor(conn).id
    for role, text in VISIT[2:4]:
        new_memory(conn).record_turn(visitor_id, role, text)
    assert json.loads(store.get_memory(conn, visitor_id).summary)["format"] == "semvec-v1"

    baseline = new_memory(conn).build_context(visitor_id, "SAP?", mode="baseline")
    transcript = "\n".join(f"{role}: {text}" for role, text in VISIT[2:4])
    assert (baseline.prompt_block, baseline.turn_count) == (transcript, 2)
    semvec = new_memory(conn).build_context(visitor_id, "SAP?")
    assert semvec.mode == "semvec" and "| Turn 2 |" in semvec.prompt_block
    assert "the export is CSV only" in semvec.prompt_block
    assert new_memory(conn).build_context(visitor_id, "").turn_count == 2  # "welcome back"


def test_literal_categories_survive_reload(conn):
    """Facts of all four categories come back exactly; a repeated key replaces the value."""
    visitor_id = store.create_visitor(conn).id
    facts = [
        LiteralFact(category="decision", key="next_step", value="Pilot with Team Ledger"),
        LiteralFact(category="invariant", key="data_policy", value="No real customer data."),
        LiteralFact(category="error_pattern", key="upload", value="PDF > 10 MB fails: split it"),
        LiteralFact(category="exact_value", key="budget", value="50,000 EUR"),
    ]
    new_memory(conn).record_turn(visitor_id, "user", "Budget: 50,000 EUR.", literals=facts)
    budget = LiteralFact(category="exact_value", key="budget", value="60,000 EUR")
    new_memory(conn).record_turn(visitor_id, "user", "Correction: 60,000.", literals=[budget])

    context = new_memory(conn).build_context(visitor_id, "What is my budget?")
    assert context.literals == [*facts[:3], budget]
    for fact in context.literals:
        assert f"{fact.key} = {fact.value}" in context.prompt_block
    assert "budget = 50,000 EUR" not in context.prompt_block


def test_semvec_block_is_bounded_and_smaller_than_baseline(conn):
    """Over 16 turns the Semvec block stops growing while the transcript keeps growing."""
    visitor_id = store.create_visitor(conn).id
    memory = new_memory(conn)
    semvec, baseline = [], []
    for role, text in VISIT:
        memory.record_turn(visitor_id, role, text)
        context = memory.build_context(visitor_id, "Does it work with SAP?")
        semvec.append(context.semvec_tokens)
        baseline.append(context.baseline_tokens)
    # Measured on semvec 0.8.12: Semvec 90 tokens at turn 1, about 200 from turn 5 and 188 at
    # turn 16 (it lists at most 5 memories); the transcript grows from 21 to 269 tokens.
    assert all(a < b for a, b in pairwise(baseline))
    assert semvec[-1] <= semvec[5]
    assert semvec[-1] < baseline[-1]


def test_delete_clears_memory_with_signed_proof(conn):
    """delete() empties the memory; its certificate verifies, a tampered copy does not."""
    key = Ed25519PrivateKey.generate()
    priv_pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    pub_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    visitor_id = store.create_visitor(conn).id
    memory = new_memory(conn, signing_priv_pem=priv_pem)
    for role, text in VISIT[:2]:
        memory.record_turn(visitor_id, role, text)

    proof = memory.delete(visitor_id)
    digest = hashlib.sha256(f"{visitor_id}|{proof.deleted_at}|2".encode()).hexdigest()
    assert (proof.visitor_id, proof.deleted_turns, proof.proof_hash) == (visitor_id, 2, digest)
    assert new_memory(conn).build_context(visitor_id, "invoices?").turn_count == 0
    signed = proof.certificate | {"deleted_at": datetime.fromisoformat(proof.deleted_at)}
    certificate = DeletionCertificate(**signed)
    assert (certificate.user_id, certificate.event_count) == (visitor_id, 2)
    assert verify_certificate(certificate, pub_pem=pub_pem)
    assert not verify_certificate(replace(certificate, event_count=0), pub_pem=pub_pem)

    assert store.delete_visitor(conn, visitor_id)
    for table, column in (("visitors", "id"), ("memory", "visitor_id")):
        sql = f"SELECT COUNT(*) AS n FROM {table} WHERE {column} = ?"
        assert conn.execute(sql, (visitor_id,)).fetchone()["n"] == 0


def test_delete_without_signing_key_returns_hash_only(conn):
    """Without a configured key the proof has no certificate."""
    visitor_id = store.create_visitor(conn).id
    new_memory(conn).record_turn(visitor_id, "user", "Hello")
    proof = new_memory(conn).delete(visitor_id)
    assert (proof.deleted_turns, proof.certificate) == (1, None)
    assert store.get_memory(conn, visitor_id).summary == ""


def test_legacy_plain_text_summary_seeds_memory(conn):
    """A plain-text summary from before Semvec is read as the first entry, not as an error."""
    visitor_id = store.create_visitor(conn).id
    store.set_memory(conn, visitor_id, "Asked about SAP integration.")
    context = new_memory(conn).build_context(visitor_id, "SAP?", mode="baseline")
    assert (context.prompt_block, context.turn_count) == ("memory: Asked about SAP integration.", 1)

    new_memory(conn).record_turn(visitor_id, "user", "I am back.")
    context = new_memory(conn).build_context(visitor_id, "SAP?")
    assert context.turn_count == 2 and "Asked about SAP integration." in context.prompt_block


def test_a_turn_that_utf8_cannot_encode_is_read_as_plain_text():
    """An escaped lone surrogate would break the next model request: plain-text fallback."""
    envelope = {"format": "semvec-v1", "state_b64": "AAAA", "literals": []}
    payload = json.dumps(envelope | {"baseline_turns": ["user: hi \ud800"]})  # escaped as ASCII
    turns = stored_turns(payload)
    assert turns == [f"memory: {payload}"]
    "\n".join(turns).encode()  # no UnicodeEncodeError


def test_corrupt_envelope_raises(conn):
    """A broken Semvec state is an error; it is never replaced in silence."""
    visitor_id = store.create_visitor(conn).id
    envelope = {"format": "semvec-v1", "state_b64": "AAAA", "literals": [], "baseline_turns": []}
    store.set_memory(conn, visitor_id, json.dumps(envelope))
    with pytest.raises(ValueError, match="snapshot"):
        new_memory(conn).build_context(visitor_id, "hi")
