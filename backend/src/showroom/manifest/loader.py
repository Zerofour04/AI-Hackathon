from pathlib import Path

import yaml
from pydantic import ValidationError

from .schema import Manifest

MANIFEST_NAMES = ("showroom.yaml", "showroom.yml")


class ManifestError(Exception):
    """A manifest is missing or invalid. `problems` holds human-readable messages."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def find_manifest(repo_dir: Path) -> Path:
    for name in MANIFEST_NAMES:
        candidate = repo_dir / name
        if candidate.is_file():
            return candidate
    raise ManifestError([f"no showroom.yaml found in the repository root ({repo_dir.name})"])


def parse_manifest(path: Path) -> Manifest:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ManifestError([f"invalid YAML: {exc}"]) from exc

    try:
        return Manifest.model_validate(data)
    except ValidationError as exc:
        raise ManifestError([format_validation_error(e) for e in exc.errors()]) from exc


def load_manifest(repo_dir: Path) -> Manifest:
    """Load, validate and check that every file the manifest references exists."""
    manifest = parse_manifest(find_manifest(repo_dir))
    missing = [f for f in manifest.referenced_files() if not (repo_dir / f).is_file()]
    if missing:
        raise ManifestError([f"referenced file not found: {f}" for f in missing])
    return manifest


def format_validation_error(error: dict) -> str:
    location = ".".join(str(part) for part in error["loc"])
    message = error["msg"].removeprefix("Value error, ")
    return f"{location}: {message}" if location else message
