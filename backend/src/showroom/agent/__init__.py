"""Showroom agent (owner: Alex).

Input from the backend (see `showroom.models`):
- `ContextBundle` from `GET /api/prototypes/{id}/context`: manifest, docs, Mermaid diagrams
- visitor memory from `GET/PUT /api/visitors/{id}/memory`

Expected output per chat turn: text plus actions such as
`{"type": "show_step", "step_id": "..."}` or `{"type": "highlight_anchor", "anchor_id": "..."}`,
with IDs that exist in the manifest. See docs/PROJECT.md §5.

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
