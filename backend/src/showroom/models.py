"""API and interface models shared between backend, agent and frontend.

`ContextBundle` is the handover to the agent (see CLAUDE.md, "Team and ownership").
Changes here must be agreed with the agent and frontend owners.
"""

import mimetypes
import re
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from .manifest.schema import EMAIL_PATTERN, Contact, Link, Manifest


class Document(BaseModel):
    kind: Literal["readme", "faq", "doc"]
    path: str
    content: str


class Diagram(BaseModel):
    """A Mermaid diagram extracted from a Markdown file of the prototype repo."""

    title: str | None
    source_path: str
    mermaid: str


class AssetFile(BaseModel):
    """An image of a captured demo, addressed by its path in the repository."""

    path: str
    media_type: str
    content: bytes

    @classmethod
    def from_file(cls, path: str, file: Path) -> "AssetFile":
        media_type = mimetypes.guess_type(path)[0] or "application/octet-stream"
        return cls(path=path, media_type=media_type, content=file.read_bytes())


class Source(BaseModel):
    kind: Literal["github", "local"]
    url: str | None = None
    commit_sha: str | None = None
    extracted_at: datetime


DemoKind = Literal["live", "video", "slides", "screenshot", "link"]


class Demo(BaseModel):
    """Demo material of a prototype. Either an external `url` or an uploaded file at `file_url`."""

    id: int
    prototype_id: str
    kind: DemoKind
    title: str
    description: str | None
    url: str | None = Field(description="External link, e.g. YouTube, Loom, Google Slides.")
    file_url: str | None = Field(description="Uploaded file, served by the backend.")
    media_type: str | None
    step_id: str | None = Field(description="Tour step this material belongs to.")
    position: int
    created_at: datetime


class CreateDemo(BaseModel):
    kind: DemoKind
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    url: str = Field(pattern=r"^https://\S+$", max_length=2000)
    step_id: str | None = None


class ContextBundle(BaseModel):
    """Everything the agent needs to demo one prototype.

    Captured step images are served at `/api/assets/{manifest.id}/{step.image}`.
    """

    manifest: Manifest
    documents: list[Document]
    diagrams: list[Diagram]
    demos: list[Demo] = []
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


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    prototype_id: str | None = Field(default=None, description="The open project, if any")
    visitor_id: str | None = Field(default=None, description="Only after the visitor's consent")
    messages: list[ChatMessage] = Field(min_length=1, max_length=40)
    demo_state: dict = Field(default={}, description='e.g. {"current_step": "review"}')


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


# --- Submissions (self-service onboarding) -----------------------------------

SubmissionStatus = Literal["pending", "draft", "failed", "published"]


class CreateSubmission(BaseModel):
    github_url: str = Field(examples=["https://github.com/team/prototype"])


class UpdateSubmission(BaseModel):
    manifest: dict = Field(description="The full edited draft (showroom.yaml content).")


class SubmissionView(BaseModel):
    id: str
    github_url: str
    status: SubmissionStatus
    manifest: dict = Field(description="Draft dataset, filled by the AI harvester.")
    problems: list[str] = Field(description="What must be fixed before publishing.")
    error: str | None = Field(description="Why the harvest failed (status 'failed').")
    prototype_id: str | None = Field(description="Set once published.")
    documents: list[Document]
    diagrams: list[Diagram]
    assets: list[str] = Field(description="Paths of harvested images.")
    created_at: datetime
    updated_at: datetime


class SubmissionCreated(SubmissionView):
    edit_token: str = Field(
        description="Shown only once. Send as X-Edit-Token to view, edit and publish."
    )


# --- Projects (showroom frontend) ---------------------------------------------


_EMAIL = re.compile(EMAIL_PATTERN)


def _team_contact(m: Manifest) -> list[Contact]:
    """Card contact from the manifest's team. Team fields are free text, so take only what
    passes Contact's checks: a bad team entry must not break the project listing."""
    name = m.team.name.strip()[:100]
    if not name:
        return []
    contact = (m.team.contact or "").strip()
    # length first: the regex must never see unbounded input
    email = contact if len(contact) <= 200 and _EMAIL.fullmatch(contact) else None
    return [Contact(name=name, role="Team", email=email)]


class Project(BaseModel):
    """A published prototype as a project card for the showroom frontend."""

    id: str
    title: str
    topic: str | None
    size: str | None
    goal: str
    challenges: list[str]
    learnings: list[str]
    links: list[Link]
    contacts: list[Contact]
    preview_url: str | None = None

    @classmethod
    def from_manifest(cls, m: Manifest) -> "Project":
        contacts = m.contacts or _team_contact(m)
        return cls(
            id=m.id,
            title=m.name,
            topic=m.topic,
            size=m.size,
            goal=m.goal or m.one_liner,
            challenges=m.challenges,
            learnings=m.learnings,
            links=m.links,
            contacts=contacts,
            preview_url=f"/api/assets/{m.id}/{m.preview}" if m.preview else None,
        )
