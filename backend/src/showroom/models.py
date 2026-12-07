"""API and interface models shared between backend, agent and frontend.

`ContextBundle` is the handover to the agent (see CLAUDE.md, "Team and ownership").
Changes here must be agreed with the agent and frontend owners.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from .manifest.schema import Manifest


class Document(BaseModel):
    kind: Literal["readme", "faq", "doc"]
    path: str
    content: str


class Diagram(BaseModel):
    """A Mermaid diagram extracted from a Markdown file of the prototype repo."""

    title: str | None
    source_path: str
    mermaid: str


class Source(BaseModel):
    kind: Literal["github", "local"]
    url: str | None = None
    commit_sha: str | None = None
    extracted_at: datetime


class ContextBundle(BaseModel):
    """Everything the agent needs to demo one prototype.

    Captured step images are served at `/api/assets/{manifest.id}/{step.image}`.
    """

    manifest: Manifest
    documents: list[Document]
    diagrams: list[Diagram]
    source: Source


class PrototypeSummary(BaseModel):
    id: str
    name: str
    one_liner: str
    status: str
    mode: Literal["live", "captured"]
    team: str
    source: Source


class RegisterPrototype(BaseModel):
    github_url: str = Field(examples=["https://github.com/team/prototype"])


class CreateVisitor(BaseModel):
    consent: bool


class Visitor(BaseModel):
    id: str
    created_at: datetime


class Memory(BaseModel):
    summary: str
    updated_at: datetime | None = None


class UpdateMemory(BaseModel):
    summary: str = Field(max_length=4000)


EventType = Literal[
    "tour_started",
    "step_viewed",
    "question_asked",
    "limit_stated",
    "tour_completed",
    "drop_off",
    "handover_requested",
]


class CreateEvent(BaseModel):
    prototype_id: str
    type: EventType
    visitor_id: str | None = None
    step_id: str | None = None
    payload: dict = {}
