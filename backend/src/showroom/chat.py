"""Chat contract between the backend route (Ben) and the agent (Alex), see docs/PROJECT.md §8.

The agent is an async generator, configured with the AGENT env var as "<module>:<function>":

    async def run_agent(messages, catalog, bundle, demo_state, memory):
        yield TextDelta("Here are the finance projects. ")
        yield {"type": "filter", "topic": "Finance"}
        yield {"type": "startTour", "id": "invoice-ai", "stepId": "costs"}

- ``messages``: the conversation, oldest first (``ChatMessage`` with role and content).
- ``catalog``: every published project (``CatalogEntry``: id, name, one_liner, topic).
- ``bundle``: ``ContextBundle`` of the open project (manifest, README/FAQ, diagrams, demos),
  or ``None`` when the visitor has not opened one.
- ``demo_state``: what the frontend shows now, e.g. ``{"current_step": "review"}``.
- ``memory``: the visitor's ``Memory`` (summary), or ``None`` without a visitor or consent.

Commands are the frontend's command objects (frontend/src/actions/commands.ts), as dicts or
``Command`` models. The backend streams text and commands and drops every command whose ids
are not known: project ids, topics, and the step, anchor and diagram ids of the project.
"""

import importlib
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from .manifest.schema import Manifest
from .models import ChatMessage, ContextBundle, Memory


@dataclass(frozen=True)
class TextDelta:
    delta: str


class _Command(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Highlight(_Command):
    type: Literal["highlight"]
    ids: list[str] = Field(max_length=50)  # empty clears the highlight


class Filter(_Command):
    type: Literal["filter"]
    topic: str | None  # None shows all


class OpenDetail(_Command):
    type: Literal["openDetail"]
    id: str


class CloseDetail(_Command):
    type: Literal["closeDetail"]


class StartTour(_Command):
    type: Literal["startTour"]
    id: str
    stepId: str | None = None


class EndTour(_Command):
    type: Literal["endTour"]


class ShowStep(_Command):
    type: Literal["showStep"]
    id: str | None = None  # the project whose tour it is for; defaults to the active project
    stepId: str


class HighlightAnchor(_Command):
    type: Literal["highlightAnchor"]
    id: str | None = None  # as in ShowStep
    anchorId: str


class ShowDiagram(_Command):
    type: Literal["showDiagram"]
    id: str | None = None  # defaults to the open project
    index: int = Field(ge=0)


class CloseDiagram(_Command):
    type: Literal["closeDiagram"]


Command = Annotated[
    Highlight
    | Filter
    | OpenDetail
    | CloseDetail
    | StartTour
    | EndTour
    | ShowStep
    | HighlightAnchor
    | ShowDiagram
    | CloseDiagram,
    Field(discriminator="type"),
]
_command = TypeAdapter(Command)


class CatalogEntry(BaseModel):
    id: str
    name: str
    one_liner: str
    topic: str | None


AgentEvent = TextDelta | dict | BaseModel
Agent = Callable[
    [list[ChatMessage], list[CatalogEntry], ContextBundle | None, dict, Memory | None],
    AsyncIterator[AgentEvent],
]


def load_agent(spec: str) -> Agent:
    module_name, _, attribute = spec.partition(":")
    return getattr(importlib.import_module(module_name), attribute)


class CommandGuard:
    """Checks the agent's commands against what exists, like the frontend's guardCommand."""

    def __init__(
        self,
        catalog: list[CatalogEntry],
        manifests: dict[str, Manifest],
        diagram_counts: dict[str, int],
        open_project: str | None,
    ):
        self.ids = {entry.id for entry in catalog}
        self.topics = {entry.topic.casefold(): entry.topic for entry in catalog if entry.topic}
        self.manifests = manifests
        self.diagram_counts = diagram_counts
        # The project that showStep, highlightAnchor and showDiagram refer to if they name none.
        self.active = open_project

    def check(self, raw: Any) -> dict | None:
        """Return the command as a dict for the frontend, or None if it must be dropped."""
        data = raw.model_dump(exclude_none=True) if isinstance(raw, BaseModel) else raw
        try:
            cmd = _command.validate_python(data)
        except ValidationError:
            return None
        out = cmd.model_dump()
        match cmd:
            case Highlight(ids=ids):
                if any(i not in self.ids for i in ids):
                    return None
            case Filter(topic=topic) if topic is not None:
                if topic.casefold() not in self.topics:
                    return None
                out["topic"] = self.topics[topic.casefold()]
            case OpenDetail(id=pid):
                if pid not in self.ids:
                    return None
                self.active = pid
            case StartTour(id=pid, stepId=step):
                if pid not in self.ids or (step and step not in self._steps(pid)):
                    return None
                self.active = pid
            case ShowStep(id=pid, stepId=step):
                if step not in self._steps(pid or self.active):
                    return None
            case HighlightAnchor(id=pid, anchorId=anchor):
                manifest = self.manifests.get(pid or self.active or "")
                if not manifest or anchor not in {a.id for a in manifest.anchors}:
                    return None
            case ShowDiagram(id=pid, index=index):
                target = pid or self.active
                if not target or index >= self.diagram_counts.get(target, 0):
                    return None
        return {k: v for k, v in out.items() if v is not None or k == "topic"}

    def _steps(self, project_id: str | None) -> set[str]:
        manifest = self.manifests.get(project_id or "")
        return {step.id for step in manifest.steps} if manifest else set()


async def fallback_agent(
    messages: list[ChatMessage],
    catalog: list[CatalogEntry],
    bundle: ContextBundle | None,
    demo_state: dict,
    memory: Memory | None,
) -> AsyncIterator[AgentEvent]:
    """Placeholder until the AI agent is connected: no understanding, fixed answers."""
    yield TextDelta("(The AI agent is not connected yet, so this is a fixed answer.)\n\n")
    question = messages[-1].content.casefold()

    if bundle is None:
        topic = next((e.topic for e in catalog if e.topic and e.topic.casefold() in question), None)
        named = next((e for e in catalog if e.name.casefold() in question), None)
        if named:
            yield TextDelta(f"**{named.name}**: {named.one_liner}")
            yield {"type": "openDetail", "id": named.id}
        elif topic:
            matches = [e for e in catalog if e.topic == topic]
            yield TextDelta(f"Projects on {topic}: " + ", ".join(e.name for e in matches))
            yield {"type": "filter", "topic": topic}
            yield {"type": "highlight", "ids": [e.id for e in matches]}
        else:
            yield TextDelta("Projects in the showroom: " + ", ".join(e.name for e in catalog))
        return

    manifest = bundle.manifest
    steps = manifest.steps
    current = demo_state.get("current_step")
    ids = [step.id for step in steps]
    index = ids.index(current) + 1 if current in ids else 0
    if index < len(steps):
        step = steps[index]
        yield TextDelta(f"**{manifest.name}**, step {index + 1} of {len(steps)}: ")
        yield TextDelta(f"**{step.title}**. {step.explanation}\n\n")
        if current in ids:
            yield {"type": "showStep", "stepId": step.id}
        else:
            yield {"type": "startTour", "id": manifest.id, "stepId": step.id}
    else:
        yield TextDelta(f"That was the whole tour of **{manifest.name}**.\n\n")
    yield TextDelta("What it cannot do yet: " + " ".join(manifest.limits))
