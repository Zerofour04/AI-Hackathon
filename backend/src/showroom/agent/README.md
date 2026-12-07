# Agent: visitor memory (Semvec)

`VisitorMemory` remembers what a visitor said, across visits. Each turn is embedded and
folded into a [Semvec](https://pypi.org/project/semvec/) state, so the agent gets a block of
about 200 tokens instead of the whole transcript. The transcript is kept as a baseline, and
every context reports the token counts of both (A/B).

```python
from showroom import store
from showroom.agent import LiteralFact, OpenAIEmbedder, StoreMemoryStorage, VisitorMemory

memory = VisitorMemory(StoreMemoryStorage(conn), OpenAIEmbedder())  # reads OPENAI_API_KEY
visitor_id = store.create_visitor(conn).id  # only after the visitor's consent

fact = LiteralFact(category="exact_value", key="budget", value="50,000 EUR")
memory.record_turn(visitor_id, "user", "Does it work with SAP? Budget: 50k.", literals=[fact])
memory.record_turn(visitor_id, "assistant", "Not yet: the export is CSV only.")

context = memory.build_context(visitor_id, "What did I ask last time?")  # or mode="baseline"
context.prompt_block  # also: semvec_tokens, baseline_tokens, literals, turn_count

proof = memory.delete(visitor_id)  # "forget me"; store.delete_visitor removes all rows
```

- Literal categories: `decision`, `invariant`, `error_pattern`, `exact_value`. They are kept
  verbatim; a fact with a known key replaces the old value.
- `SEMVEC_LICENSE_KEY` is optional and read by Semvec itself. Without it, Semvec runs as the
  community tier. Check: `uv run python -c "import semvec; print(semvec.SemvecState().tier)"`.
- Signed deletion certificates: set `SEMVEC_COMPLIANCE_PRIVKEY_PEM` (or `_FILE`) to an
  Ed25519 PEM key, or pass `signing_priv_pem`. Without a key, `delete` returns only a
  SHA-256 hash. Check a certificate with `semvec.compliance.certificates.verify_certificate`.

## Limits

- The envelope is stored in `memory.summary` (about 84 KB after 12 turns at 256 dimensions).
  `GET /api/visitors/{id}/memory` returns it. A plain-text `PUT` replaces it; the next load
  reads that text as a legacy summary, and the Semvec state starts again from it.
  Agree on this with the backend and frontend owners before the agent uses it.
- `record_turn` reads, changes and writes the envelope: two parallel turns of one visitor
  can lose one of them.
- With short turns, Semvec saves tokens only from about turn 12 (its block costs about 200).
- tiktoken downloads the `o200k_base` file (3.4 MB) on first use and caches it
  (`TIKTOKEN_CACHE_DIR`, default `/tmp/data-gym-cache`). Without network or cache, counting fails.
