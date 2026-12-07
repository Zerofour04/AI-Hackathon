"""Showroom agent (owner: Alex).

Input from the backend (see `showroom.models`):
- `ContextBundle` from `GET /api/prototypes/{id}/context`: manifest, docs, Mermaid diagrams
- visitor memory from `GET/PUT /api/visitors/{id}/memory`

Chat: `showroom.agent.chat.run_agent` (`AGENT=showroom.agent.chat:run_agent`) streams text and
frontend command objects such as `{"type": "showStep", "stepId": "..."}`, with IDs from the
catalog and the manifest.
See docs/PROJECT.md §5 and §8. It is not re-exported here: `python -m showroom.agent.chat`
would then import the module twice.

Visitor memory: `VisitorMemory` on Semvec, with an `Embedder`; usage in README.md here.
"""

from .embeddings import Embedder, OpenAIEmbedder
from .memory import (
    DeletionProof,
    LiteralCategory,
    LiteralFact,
    MemoryContext,
    MemoryMode,
    MemoryStorage,
    StoreMemoryStorage,
    VisitorMemory,
)

__all__ = [
    "DeletionProof",
    "Embedder",
    "LiteralCategory",
    "LiteralFact",
    "MemoryContext",
    "MemoryMode",
    "MemoryStorage",
    "OpenAIEmbedder",
    "StoreMemoryStorage",
    "VisitorMemory",
]
