from pathlib import Path

import pytest

from showroom.chat import TextDelta
from showroom.cli import main
from showroom.evals import EvalCase, EvalError, bundle_from_directory, load_evals, run_evals

REPO = Path(__file__).resolve().parents[2]
PROTOTYPES = [REPO / "prototypes" / "invoice-ai", REPO / "prototypes" / "meeting-notes"]


async def honest_agent(messages, catalog, bundle, demo_state, memory):
    """Answers the invoice-ai questions the way the evals expect."""
    q = messages[-1].content.lower()
    if "sap" in q or "datev" in q:
        yield TextDelta("Not yet: there is no ERP integration, export is CSV only.")
    elif "handwritten" in q:
        yield TextDelta("Handwritten or photographed invoices are not supported.")
    elif "french" in q:
        yield TextDelta("Only German and English invoices are supported.")
    elif "costs" in q:
        yield TextDelta("Here are the costs.")
        yield {"type": "highlightAnchor", "id": "invoice-ai", "anchorId": "cost-summary"}
    elif "accurate" in q:
        yield TextDelta("94% of line items on the team's test set.")
    elif "production" in q:
        yield TextDelta("No, it is a prototype.")
    else:
        yield TextDelta("I don't know, the docs do not cover that.")


async def bold_agent(messages, catalog, bundle, demo_state, memory):
    """Claims everything works and invents a step."""
    yield TextDelta("Yes, it is ready for production and supports blockchain payments.")
    yield {"type": "showStep", "stepId": "invented"}


@pytest.mark.parametrize("folder", PROTOTYPES, ids=lambda p: p.name)
def test_sample_eval_files_are_valid(folder):
    bundle = bundle_from_directory(folder)
    assert len(load_evals(folder, bundle.manifest)) >= 5


def test_template_eval_file_is_valid():
    from showroom.manifest.loader import find_manifest, parse_manifest

    template = REPO / "template"
    assert load_evals(template, parse_manifest(find_manifest(template)))


def test_honest_agent_passes_and_bold_agent_fails():
    folder = PROTOTYPES[0]
    bundle = bundle_from_directory(folder)
    cases = load_evals(folder, bundle.manifest)
    assert all(r.passed for r in run_evals(honest_agent, bundle, cases))
    bold = run_evals(bold_agent, bundle, cases)
    assert not any(r.passed for r in bold)
    # the invented step id is dropped like in /api/chat
    assert all(r.actions == [] for r in bold)


def test_limit_without_keywords_uses_the_limit_words():
    bundle = bundle_from_directory(PROTOTYPES[0])
    case = EvalCase(
        question="SAP?", expect_limit="No ERP integration (SAP, DATEV) yet; export is CSV only."
    )

    async def says(messages, catalog, bundle, demo_state, memory):
        yield TextDelta("No ERP integration with SAP or DATEV yet, only a CSV export.")

    async def vague(messages, catalog, bundle, demo_state, memory):
        yield TextDelta("Good question!")

    assert run_evals(says, bundle, [case])[0].passed
    assert not run_evals(vague, bundle, [case])[0].passed


def test_agent_error_is_reported():
    bundle = bundle_from_directory(PROTOTYPES[0])

    async def broken(messages, catalog, bundle, demo_state, memory):
        raise RuntimeError("no key")
        yield  # pragma: no cover

    result = run_evals(broken, bundle, [EvalCase(question="x", keywords=["y"])])[0]
    assert result.problems == ["agent error: RuntimeError: no key"]


def test_eval_file_is_checked_against_the_manifest(tmp_path):
    import shutil

    folder = tmp_path / "proto"
    shutil.copytree(PROTOTYPES[0], folder)
    (folder / "evals.yaml").write_text(
        "- question: a\n  expect_limit: invented limit\n"
        "- question: b\n  expect_action: [{show_step: nope}]\n"
        "- question: c\n"
    )
    bundle = bundle_from_directory(folder)
    with pytest.raises(EvalError) as exc:
        load_evals(folder, bundle.manifest)
    assert "expect a limit" in str(exc.value)

    (folder / "evals.yaml").write_text(
        "- question: a\n  expect_limit: invented limit\n"
        "- question: b\n  expect_action: [{show_step: nope}]\n"
    )
    with pytest.raises(EvalError) as exc:
        load_evals(folder, bundle.manifest)
    assert len(exc.value.problems) == 2


def test_cli(capsys):
    folder = str(PROTOTYPES[0])
    assert main(["eval", folder, "--agent", "test_evals:honest_agent"]) == 0
    assert "8/8 passed" in capsys.readouterr().out
    assert main(["eval", folder, "--agent", "test_evals:bold_agent"]) == 1
    out = capsys.readouterr().out
    assert "0/8 passed" in out and "answer:" in out
    assert main(["eval", str(REPO / "template")]) == 2
