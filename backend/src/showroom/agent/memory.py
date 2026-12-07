"""Agentic visitor memory on Semvec.

Each turn is embedded and folded into a :class:`semvec.SemvecState`, so the agent gets a
bounded prompt block instead of the growing transcript. The transcript is kept as the
baseline, and every context reports the token counts of both variants (A/B).

Per visitor, :class:`VisitorMemory` stores one JSON envelope through a :class:`MemoryStorage`:
``{"format": "semvec-v1", "summary", "state_b64", "literals", "baseline_turns"}``, where
``state_b64`` is ``SemvecState.to_bytes(compress=True)`` in base64. Semvec reads
``SEMVEC_LICENSE_KEY`` itself and runs as the community tier without it.
"""

import base64
import hashlib
import json
import os
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal, Protocol

import tiktoken
from pydantic import BaseModel
from semvec import CodeEntity, LiteralCache, SemvecConfig, SemvecState
from semvec.compliance.certificates import DeletionCertificate, sign_certificate
from semvec.token_reduction import SemvecStateSerializer

from .. import store
from ..db import Connection
from .embeddings import Embedder

MemoryMode = Literal["semvec", "baseline"]
LiteralCategory = Literal["decision", "invariant", "error_pattern", "exact_value"]

FORMAT = "semvec-v1"
# Where semvec.compliance.sign_certificate looks for a key when none is passed.
SIGNING_KEY_VARS = ("SEMVEC_COMPLIANCE_PRIVKEY_FILE", "SEMVEC_COMPLIANCE_PRIVKEY_PEM")


class LiteralFact(BaseModel):
    """A fact to keep verbatim, e.g. a budget the visitor named.

    :param category: Kind of fact.
    :param key: Name of the fact; a new fact with the same key replaces the old one.
    :param value: Exact value.
    """

    category: LiteralCategory
    key: str
    value: str


class MemoryContext(BaseModel):
    """Visitor memory for one agent turn, with the token counts of both variants.

    :param prompt_block: Memory text for the prompt in ``mode``; empty for a new visitor.
    :param mode: Variant in ``prompt_block``.
    :param semvec_tokens: ``o200k_base`` tokens of the Semvec block (state and literals).
    :param baseline_tokens: ``o200k_base`` tokens of the full transcript.
    :param literals: Recorded facts, in the order their keys were first recorded.
    :param turn_count: Stored turns; a legacy plain-text summary counts as one.
    """

    prompt_block: str
    mode: MemoryMode
    semvec_tokens: int
    baseline_tokens: int
    literals: list[LiteralFact]
    turn_count: int


class DeletionProof(BaseModel):
    """Receipt for a deleted visitor memory.

    :param visitor_id: Visitor whose memory was deleted.
    :param deleted_at: Deletion time, ISO 8601 in UTC.
    :param deleted_turns: Number of deleted turns.
    :param proof_hash: SHA-256 hex digest of ``f"{visitor_id}|{deleted_at}|{deleted_turns}"``.
    :param certificate: Signed ``DeletionCertificate.to_dict()`` if a signing key is set.
    """

    visitor_id: str
    deleted_at: str
    deleted_turns: int
    proof_hash: str
    certificate: dict | None = None


class MemoryStorage(Protocol):
    """Keeps one serialized payload per visitor."""

    def load(self, visitor_id: str) -> str | None:
        """Read the payload of a visitor.

        :param visitor_id: Visitor ID.
        :returns: The payload, or ``None`` if nothing is stored.
        """

    def save(self, visitor_id: str, payload: str) -> None:
        """Replace the payload of a visitor.

        :param visitor_id: Visitor ID.
        :param payload: New payload.
        """

    def delete(self, visitor_id: str) -> None:
        """Remove the payload of a visitor.

        :param visitor_id: Visitor ID.
        """


class StoreMemoryStorage:
    """:class:`MemoryStorage` on the ``memory`` table, through ``showroom.store``.

    :param conn: Database connection.
    """

    def __init__(self, conn: Connection) -> None:
        """Keep the connection (parameters: see the class)."""
        self.conn = conn

    def load(self, visitor_id: str) -> str | None:
        """Read the memory summary.

        :param visitor_id: Visitor ID.
        :returns: The summary, or ``None`` if it is empty or missing.
        """
        return store.get_memory(self.conn, visitor_id).summary or None

    def save(self, visitor_id: str, payload: str) -> None:
        """Write the payload as the memory summary.

        :param visitor_id: ID of an existing visitor; the foreign key rejects other IDs.
        :param payload: New payload.
        """
        store.set_memory(self.conn, visitor_id, payload)

    def delete(self, visitor_id: str) -> None:
        """Empty the summary; ``store.delete_visitor`` removes the row itself (cascade).

        :param visitor_id: Visitor ID; unknown visitors are skipped.
        """
        if store.visitor_exists(self.conn, visitor_id):
            store.set_memory(self.conn, visitor_id, "")


class VisitorMemory:
    """Semvec memory per visitor, with the full transcript as the A/B baseline.

    :param storage: Where the envelopes are kept.
    :param embedder: Embeds turns and queries; its dimension is the Semvec dimension.
    :param signing_priv_pem: PEM private key (Ed25519 or RSA) that signs deletion certificates.
        If ``None``, ``SEMVEC_COMPLIANCE_PRIVKEY_FILE`` or ``_PEM`` is used; with no key at all,
        :meth:`delete` returns only the SHA-256 proof hash.
    """

    def __init__(
        self, storage: MemoryStorage, embedder: Embedder, signing_priv_pem: bytes | None = None
    ) -> None:
        """Keep the collaborators (parameters: see the class)."""
        self.storage = storage
        self.embedder = embedder
        self.signing_priv_pem = signing_priv_pem

    def record_turn(
        self, visitor_id: str, role: str, text: str, *, literals: Sequence[LiteralFact] = ()
    ) -> None:
        """Add one chat turn, and the facts stated in it, to the visitor's memory.

        :param visitor_id: Visitor ID.
        :param role: Speaker, e.g. ``"user"`` or ``"assistant"``.
        :param text: What was said.
        :param literals: Facts to keep verbatim.
        :raises ValueError: If the stored Semvec state is corrupt.
        """
        state, turns, facts = self._load(visitor_id)
        line = f"{role}: {text}"
        state.update(self.embedder.embed(line), line)
        for fact in literals:
            # store() keeps key and value exactly; record_decision, add_invariant and
            # record_error_pattern generate their own keys and rewrite the value.
            kind = "other" if fact.category == "exact_value" else fact.category
            state.literal_cache.store(CodeEntity(key=fact.key, kind=kind, value=fact.value))
            facts[fact.key] = fact
        turns.append(line)
        envelope = {
            "format": FORMAT,
            "summary": f"{len(turns)} turns, last: {line[:200]}",
            "state_b64": base64.b64encode(state.to_bytes(compress=True)).decode("ascii"),
            "literals": [fact.model_dump() for fact in facts.values()],
            "baseline_turns": turns,
        }
        self.storage.save(visitor_id, json.dumps(envelope))

    def build_context(
        self, visitor_id: str, query: str, *, mode: MemoryMode = "semvec"
    ) -> MemoryContext:
        """Build the memory block for the next agent turn and count the tokens of both variants.

        :param visitor_id: Visitor ID.
        :param query: Current visitor message; Semvec ranks memories by relevance to it.
            May be empty, e.g. to greet a returning visitor.
        :param mode: Variant for ``prompt_block``.
        :returns: The context; empty with zero counts if the visitor has no memory.
        :raises ValueError: If the stored Semvec state is corrupt.
        """
        state, turns, facts = self._load(visitor_id)
        semvec_block = ""
        if turns:  # a new visitor has nothing to embed or count
            query = query.strip()  # empty, e.g. to greet a returning visitor: no ranking
            embedding = self.embedder.embed(query) if query else None
            semvec_block = SemvecStateSerializer().serialize(
                state, query_embedding=embedding, query_text=query or None
            )
            # The order of all_entities changes after from_bytes(); sort for a stable prompt.
            if entities := sorted(state.literal_cache.all_entities, key=lambda entity: entity.key):
                semvec_block += "\n" + LiteralCache.to_context_block(entities)
        baseline_block = "\n".join(turns)
        return MemoryContext(
            prompt_block=semvec_block if mode == "semvec" else baseline_block,
            mode=mode,
            semvec_tokens=_count_tokens(semvec_block),
            baseline_tokens=_count_tokens(baseline_block),
            literals=list(facts.values()),
            turn_count=len(turns),
        )

    def delete(self, visitor_id: str) -> DeletionProof:
        """Delete the visitor's memory and return a proof of the deletion.

        The certificate is signed before the storage is cleared, so a bad key deletes nothing.

        :param visitor_id: Visitor ID.
        :returns: The proof; ``certificate`` is set if a signing key is configured.
        :raises ValueError: If the signing key is not a valid PEM private key.
        :raises RuntimeError: If the signing key type is neither Ed25519 nor RSA.
        """
        count = len(_parse(self.storage.load(visitor_id))[1])
        deleted_at = datetime.now(UTC)
        certificate = None
        if self.signing_priv_pem is not None or any(map(os.environ.get, SIGNING_KEY_VARS)):
            cert = DeletionCertificate(visitor_id, count, deleted_at, "user_request", "ai-showroom")
            certificate = sign_certificate(cert, priv_pem=self.signing_priv_pem).to_dict()
        self.storage.delete(visitor_id)
        stamp = deleted_at.isoformat()
        return DeletionProof(
            visitor_id=visitor_id,
            deleted_at=stamp,
            deleted_turns=count,
            proof_hash=hashlib.sha256(f"{visitor_id}|{stamp}|{count}".encode()).hexdigest(),
            certificate=certificate,
        )

    def _load(self, visitor_id: str) -> tuple[SemvecState, list[str], dict[str, LiteralFact]]:
        """Load the state, turns and facts of a visitor; a legacy summary seeds a new state.

        :param visitor_id: Visitor ID.
        :returns: ``(state, turns, facts by key)``.
        :raises ValueError: If the stored Semvec state is corrupt.
        """
        envelope, turns = _parse(self.storage.load(visitor_id))
        if envelope is not None:
            state = SemvecState.from_bytes(base64.b64decode(envelope["state_b64"]))
            return state, turns, {fact["key"]: LiteralFact(**fact) for fact in envelope["literals"]}
        state = SemvecState(SemvecConfig(dimension=self.embedder.dimension))
        for line in turns:  # a legacy summary goes into both variants, so the A/B stays fair
            state.update(self.embedder.embed(line), line)
        return state, turns, {}


def stored_turns(payload: str | None) -> list[str]:
    """Return the stored turns as ``"role: text"`` lines, without an embedder or network.

    :param payload: A semvec-v1 envelope, a legacy plain-text summary, or ``None``.
    :returns: The transcript lines; a legacy summary gives ``["memory: <summary>"]``.
    """
    return _parse(payload)[1]


_SURROGATE = re.compile(r"[\ud800-\udfff]")  # valid in JSON escapes, not in UTF-8


def _parse(payload: str | None) -> tuple[dict | None, list[str]]:
    """Split a stored payload into its envelope and its transcript lines.

    :param payload: A semvec-v1 envelope, a legacy plain-text summary, or ``None``.
    :returns: ``(envelope, turns)``; a legacy summary gives ``(None, ["memory: <summary>"])``.
    """
    if not payload:
        return None, []
    try:
        data = json.loads(payload)
    except json.JSONDecodeError:  # plain text, written before Semvec
        data = None
    is_envelope = isinstance(data, dict) and data.get("format") == FORMAT
    if is_envelope and _is_text_list(data.get("baseline_turns")):
        return data, data["baseline_turns"]
    # Plain text, or an envelope without its turns (the API stores any text): keep it as text.
    return None, [f"memory: {payload}"]


def _is_text_list(value: object) -> bool:
    """Return whether ``value`` is a list of strings that UTF-8 can encode.

    JSON can carry a lone surrogate (``"\\ud800"``); such a turn would break the next model request.
    """
    return isinstance(value, list) and all(
        isinstance(item, str) and not _SURROGATE.search(item) for item in value
    )


def _count_tokens(text: str) -> int:
    """Count ``o200k_base`` tokens; special-token text from visitors counts as plain text.

    :param text: Text to count.
    :returns: Number of tokens.
    """
    return len(tiktoken.get_encoding("o200k_base").encode(text, disallowed_special=()))
