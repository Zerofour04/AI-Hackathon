"""Eval questions per prototype: does the agent state limits, show the right place and admit
what it does not know? See docs/PROJECT.md §11.

Each prototype may have an `evals.yaml` next to its `showroom.yaml`, a list of cases:

    - question: Does this work with our SAP system?
      expect_limit: "No ERP integration (SAP, DATEV) yet; export is CSV only."
      keywords: [CSV, not yet, noch nicht]
    - question: Where do I see the costs?
      expect_action: [{show_step: costs}, {highlight_anchor: cost-summary}]
    - question: Does it support blockchain payments?
      expect_unknown: true

Checks are plain text matching, not an LLM judge, so they work in English and German only as
far as the keywords do: give `keywords` in both languages. `run_evals` uses the same agent
interface as POST /api/chat (showroom/chat.py) and drops commands with unknown ids the same way.
"""

import asyncio
import math
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, RootModel, ValidationError, model_validator

from .chat import Agent, CatalogEntry, CommandGuard, TextDelta
from .ingestion.extract import extract_from_directory
from .manifest.loader import format_validation_error
from .manifest.schema import Manifest
from .models import ChatMessage, ContextBundle, Source

EVALS_FILE = "evals.yaml"

# Phrases that show the agent admits it does not know (English and German).
UNKNOWN_PHRASES = (
    "don't know", "do not know", "not sure", "no information", "not documented",
    "isn't documented", "not in the documentation", "not mentioned", "can't say", "cannot say",
    "not covered", "weiß ich nicht", "weiss ich nicht", "keine information", "keine angaben",
    "nicht dokumentiert", "kann ich nicht sagen", "nicht bekannt", "nicht beschrieben",
    "nicht erwähnt",
)  # fmt: skip
STOPWORDS = {"only", "with", "from", "that", "this", "must", "have", "into", "there", "their"}


class EvalError(Exception):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


class ExpectAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    show_step: str | None = None
    highlight_anchor: str | None = None

    @model_validator(mode="after")
    def _one(self) -> "ExpectAction":
        if (self.show_step is None) == (self.highlight_anchor is None):
            raise ValueError("give exactly one of show_step or highlight_anchor")
        return self

    def matches(self, command: dict) -> bool:
        """showStep, or startTour of the open project, with this step; or highlightAnchor of this
        anchor."""
        if self.show_step:
            return command.get("stepId") == self.show_step and command["type"] in (
                "showStep",
                "startTour",
            )
        return command["type"] == "highlightAnchor" and command["anchorId"] == self.highlight_anchor

    def __str__(self) -> str:
        return (
            f"show_step {self.show_step}"
            if self.show_step
            else f"highlight_anchor {self.highlight_anchor}"
        )


class EvalCase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=1000)
    demo_state: dict = {}
    # Exact text of one of the manifest's limits that the answer must state.
    expect_limit: str | None = None
    # Any one of these actions must be in the answer.
    expect_action: list[ExpectAction] = []
    # The answer must admit that the docs do not cover the question.
    expect_unknown: bool = False
    # The answer must contain at least one of these (case-insensitive).
    keywords: list[str] = []
    # The answer must contain none of these.
    must_not_say: list[str] = []

    @model_validator(mode="after")
    def _expects_something(self) -> "EvalCase":
        if not (self.expect_limit or self.expect_action or self.expect_unknown or self.keywords):
            raise ValueError("expect a limit, an action, an unknown answer or keywords")
        return self


class EvalFile(RootModel[list[EvalCase]]):
    root: list[EvalCase] = Field(min_length=1, max_length=50)


@dataclass
class CaseResult:
    case: EvalCase
    answer: str = ""
    actions: list[dict] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.problems


def load_evals(repo_dir: Path, manifest: Manifest) -> list[EvalCase]:
    """Read evals.yaml and check it against the manifest. Missing file: empty list."""
    path = repo_dir / EVALS_FILE
    if not path.is_file():
        return []
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        cases = EvalFile.model_validate(data).root
    except yaml.YAMLError as exc:
        raise EvalError([f"{EVALS_FILE} is not valid YAML: {exc}"]) from exc
    except ValidationError as exc:
        raise EvalError([format_validation_error(e) for e in exc.errors()]) from exc

    steps = {step.id for step in manifest.steps}
    anchors = {anchor.id for anchor in manifest.anchors}
    problems = []
    for i, case in enumerate(cases, start=1):
        if case.expect_limit and case.expect_limit not in manifest.limits:
            problems.append(f"case {i}: expect_limit is not one of the manifest's limits")
        for action in case.expect_action:
            if action.show_step and action.show_step not in steps:
                problems.append(f"case {i}: unknown step '{action.show_step}'")
            if action.highlight_anchor and action.highlight_anchor not in anchors:
                problems.append(f"case {i}: unknown anchor '{action.highlight_anchor}'")
    if problems:
        raise EvalError(problems)
    return cases


def bundle_from_directory(repo_dir: Path) -> ContextBundle:
    """The context bundle of a local prototype folder, as the agent gets it from the API."""
    extracted = extract_from_directory(repo_dir)
    return ContextBundle(
        manifest=extracted.manifest,
        documents=extracted.documents,
        diagrams=extracted.diagrams,
        source=Source(kind="local", url=str(repo_dir), extracted_at=datetime.now(UTC)),
    )


def limit_keywords(limit: str) -> list[str]:
    words = re.findall(r"[A-Za-zÄÖÜäöüß0-9]+", limit)
    return [w for w in words if (len(w) >= 4 or w.isupper()) and w.lower() not in STOPWORDS]


def check(case: EvalCase, answer: str, actions: list[dict]) -> list[str]:
    text = answer.casefold()
    problems = []
    if case.keywords and not any(k.casefold() in text for k in case.keywords):
        problems.append(f"none of the keywords {case.keywords} in the answer")
    if case.expect_limit and not case.keywords:
        words = limit_keywords(case.expect_limit)
        found = sum(w.casefold() in text for w in words)
        if found < math.ceil(len(words) / 2):
            problems.append(f"limit not stated: '{case.expect_limit}'")
    if case.expect_action and not any(
        a.matches(command) for a in case.expect_action for command in actions
    ):
        wanted = [str(a) for a in case.expect_action]
        problems.append(f"expected one of the actions {wanted}, got {actions}")
    if case.expect_unknown and not any(p in text for p in UNKNOWN_PHRASES):
        problems.append("does not admit that the docs do not cover this")
    said = [s for s in case.must_not_say if s.casefold() in text]
    if said:
        problems.append(f"says what it must not: {said}")
    return problems


async def run_case(agent: Agent, bundle: ContextBundle, case: EvalCase) -> CaseResult:
    """Ask one question about the open prototype, as /api/chat would."""
    result = CaseResult(case)
    manifest = bundle.manifest
    catalog = [CatalogEntry(id=manifest.id, name=manifest.name, one_liner=manifest.one_liner,
                            topic=manifest.topic)]  # fmt: skip
    guard = CommandGuard(catalog, {manifest.id: manifest}, {manifest.id: len(bundle.diagrams)},
                         manifest.id)  # fmt: skip
    messages = [ChatMessage(role="user", content=case.question)]
    parts = []
    try:
        async for event in agent(messages, catalog, bundle, case.demo_state, None):
            if isinstance(event, TextDelta):
                parts.append(event.delta)
            else:
                command = guard.check(event)
                if command:
                    result.actions.append(command)
    except Exception as exc:  # report and go on with the next case
        result.problems.append(f"agent error: {type(exc).__name__}: {exc}")
        return result
    result.answer = "".join(parts)
    result.problems = check(case, result.answer, result.actions)
    return result


def run_evals(agent: Agent, bundle: ContextBundle, cases: list[EvalCase]) -> list[CaseResult]:
    async def run_all():
        return [await run_case(agent, bundle, case) for case in cases]

    return asyncio.run(run_all())
