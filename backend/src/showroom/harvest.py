"""Harvest interface: turn a GitHub URL into a draft showroom dataset.

The AI harvester (owner: Alex) fetches the repository itself and fills the dataset with an LLM.
The backend only calls it, stores the result as a draft and lets the team edit and publish it.

To plug in a harvester, set HARVESTER to "<module>:<function>", e.g.
`showroom.agent.harvest:harvest`. The function receives the GitHub URL and returns a
`HarvestResult`, or raises `HarvestError` with a message that is shown to the team.
Until then, `basic_harvest` is used: it only works for repos that already have a showroom.yaml.

Security: anyone can submit a URL. A harvester must fetch repositories anonymously (or check
that the repository is public before using credentials), so it cannot leak private repos.
"""

import importlib
import tempfile
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, Field

from .config import get_settings
from .manifest.loader import ManifestError
from .models import AssetFile, Diagram, Document


class HarvestError(Exception):
    """The repository could not be harvested. The message is shown to the submitting team."""


class HarvestResult(BaseModel):
    manifest: dict = Field(
        description="Draft showroom.yaml content as a dict. May be incomplete: the backend "
        "validates it against the Manifest schema and shows problems to the team."
    )
    documents: list[Document] = []
    diagrams: list[Diagram] = []
    assets: list[AssetFile] = Field(
        default=[], description="Images referenced by steps[].image (captured mode)."
    )
    commit_sha: str | None = None


Harvester = Callable[[str], HarvestResult]

#: Site in the label of a link that a harvester only guessed: "<name> (LinkedIn, unconfirmed)".
#: The draft keeps such a link, so that the team can confirm it (label "<name> (LinkedIn)") or
#: delete it; publishing leaves it out (:func:`showroom.submissions.publish`).
UNCONFIRMED_LINKEDIN = "LinkedIn, unconfirmed"


def is_unconfirmed(label: str) -> bool:
    """True if a link label ends with the marker of a guess that the team has not confirmed yet.

    :param label: The label of a manifest link.
    """
    return label.endswith(f"({UNCONFIRMED_LINKEDIN})")


def load_harvester(spec: str) -> Harvester:
    module_name, _, attribute = spec.partition(":")
    return getattr(importlib.import_module(module_name), attribute)


def basic_harvest(github_url: str) -> HarvestResult:
    """Fallback without AI: use the repo's own showroom.yaml."""
    from .ingestion.extract import extract_from_directory
    from .ingestion.github import GitHubClient, GitHubError, parse_github_url

    settings = get_settings()
    # Public submissions must never use the server's GITHUB_TOKEN: it could read private
    # repositories of the token owner. Anonymous access only sees public repositories.
    client = GitHubClient(None, settings.max_repo_bytes)
    try:
        ref = parse_github_url(github_url)
        sha = client.latest_commit_sha(ref)
        with tempfile.TemporaryDirectory() as tmp:
            repo_dir = client.download(ref, sha, Path(tmp))
            if ref.subdir:
                repo_dir = repo_dir / ref.subdir
            try:
                extracted = extract_from_directory(repo_dir)
            except ManifestError as exc:
                raise HarvestError(
                    "The AI harvester is not available yet, and the repository has no valid "
                    f"showroom.yaml: {'; '.join(exc.problems)}"
                ) from exc
            assets = [AssetFile.from_file(relative, path) for relative, path in extracted.assets]
    except GitHubError as exc:
        raise HarvestError(str(exc)) from exc
    finally:
        client.close()

    return HarvestResult(
        manifest=extracted.manifest.model_dump(mode="json"),
        documents=extracted.documents,
        diagrams=extracted.diagrams,
        assets=assets,
        commit_sha=sha,
    )
