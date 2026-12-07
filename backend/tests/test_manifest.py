import copy

import pytest
from pydantic import ValidationError

from showroom.manifest.schema import Manifest

LIVE = {
    "id": "demo-app",
    "name": "Demo App",
    "one_liner": "Does a thing.",
    "problem": "A problem.",
    "audience": ["everyone"],
    "team": {"name": "Team"},
    "demo": {"mode": "live", "url": "https://example.org"},
    "anchors": [{"id": "a", "description": "A"}, {"id": "b", "description": "B"}],
    "steps": [
        {"id": "one", "title": "1", "explanation": "x", "anchor": "a"},
        {"id": "two", "title": "2", "explanation": "x", "anchor": "b"},
        {"id": "three", "title": "3", "explanation": "x", "anchor": "a"},
    ],
    "limits": ["No SAP."],
}


def variant(**changes):
    data = copy.deepcopy(LIVE)
    data.update(changes)
    return data


def test_valid_live_manifest():
    manifest = Manifest.model_validate(LIVE)
    assert manifest.status == "prototype"
    assert manifest.docs.readme == "README.md"


def test_valid_captured_manifest():
    steps = [
        {"id": f"s{i}", "title": "t", "explanation": "x", "image": f"c/{i}.png"} for i in range(3)
    ]
    manifest = Manifest.model_validate(variant(demo={"mode": "captured"}, anchors=[], steps=steps))
    assert manifest.referenced_files()[-1] == "c/2.png"


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"steps": LIVE["steps"][:2]}, "at least 3"),
        ({"limits": []}, "at least 1"),
        ({"demo": {"mode": "live"}}, "demo.url is required"),
        ({"status": "product"}, "status"),
        ({"id": "Not Valid"}, "id"),
        ({"unknown_field": 1}, "unknown_field"),
    ],
)
def test_invalid_manifests(changes, message):
    with pytest.raises(ValidationError, match=message):
        Manifest.model_validate(variant(**changes))


def test_step_must_reference_declared_anchor():
    steps = copy.deepcopy(LIVE["steps"])
    steps[0]["anchor"] = "missing"
    with pytest.raises(ValidationError, match="unknown anchor 'missing'"):
        Manifest.model_validate(variant(steps=steps))


def test_duplicate_step_ids_rejected():
    steps = copy.deepcopy(LIVE["steps"])
    steps[1]["id"] = "one"
    with pytest.raises(ValidationError, match="duplicate step ids"):
        Manifest.model_validate(variant(steps=steps))


@pytest.mark.parametrize("path", ["../secret.md", "/etc/passwd", "docs/../../x.md"])
def test_paths_must_stay_inside_repo(path):
    with pytest.raises(ValidationError, match="relative path"):
        Manifest.model_validate(variant(docs={"readme": path}))


def test_step_image_must_be_an_image():
    steps = [
        {"id": f"s{i}", "title": "t", "explanation": "x", "image": "c/page.html"} for i in range(3)
    ]
    with pytest.raises(ValidationError, match="must be an image"):
        Manifest.model_validate(variant(demo={"mode": "captured"}, anchors=[], steps=steps))
