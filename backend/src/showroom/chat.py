"""Chat contract between the backend route (Ben) and the agent (Alex), see docs/PROJECT.md §8.

The agent is an async generator, configured with the AGENT env var as "<module>:<function>":

    async def run_agent(bundle, messages, demo_state, memory):
        yield TextDelta("Not yet: ")
        yield Action("show_step", step_id="costs")

- ``bundle``: ``ContextBundle`` of the prototype (manifest, README/FAQ, diagrams, demos).
- ``messages``: the conversation, oldest first (``ChatMessage`` with role and content).
- ``demo_state``: what the frontend shows now, e.g. ``{"current_step": "review"}``.
- ``memory``: the visitor's ``Memory`` (summary), or ``None`` without a visitor or consent.

The backend streams text and actions to the frontend and drops actions whose ids are not
declared in the manifest. The agent does not touch the database or the HTTP layer.
"""

import importlib
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Literal

from .manifest.schema import Manifest
from .models import ChatMessage, ContextBundle, Memory


@dataclass(frozen=True)
class TextDelta:
    delta: str


@dataclass(frozen=True)
class Action:
    type: Literal["show_step", "highlight_anchor"]
    step_id: str | None = None
    anchor_id: str | None = None


AgentEvent = TextDelta | Action
Agent = Callable[[ContextBundle, list[ChatMessage], dict, Memory | None], AsyncIterator[AgentEvent]]


def load_agent(spec: str) -> Agent:
    module_name, _, attribute = spec.partition(":")
    return getattr(importlib.import_module(module_name), attribute)


def check_action(action: Action, manifest: Manifest) -> dict | None:
    """Return the action as an SSE payload if its id exists in the manifest, else None."""
    if action.type == "show_step":
        if action.step_id in {step.id for step in manifest.steps}:
            return {"type": "show_step", "step_id": action.step_id}
    elif action.type == "highlight_anchor":
        if action.anchor_id in {anchor.id for anchor in manifest.anchors}:
            return {"type": "highlight_anchor", "anchor_id": action.anchor_id}
    return None


async def fallback_agent(
    bundle: ContextBundle,
    messages: list[ChatMessage],
    demo_state: dict,
    memory: Memory | None,
) -> AsyncIterator[AgentEvent]:
    """Placeholder until the AI agent is connected: walks the tour and states the limits."""
    manifest = bundle.manifest
    steps = manifest.steps
    current = demo_state.get("current_step")
    ids = [step.id for step in steps]
    index = ids.index(current) + 1 if current in ids else 0

    yield TextDelta("(The AI agent is not connected yet, so this is a fixed answer.)\n\n")
    if index < len(steps):
        step = steps[index]
        yield TextDelta(f"**{manifest.name}**, step {index + 1} of {len(steps)}: ")
        yield TextDelta(f"**{step.title}**. {step.explanation}\n\n")
        yield Action("show_step", step_id=step.id)
    else:
        yield TextDelta(f"That was the whole tour of **{manifest.name}**.\n\n")
    yield TextDelta("What it cannot do yet: " + " ".join(manifest.limits))
