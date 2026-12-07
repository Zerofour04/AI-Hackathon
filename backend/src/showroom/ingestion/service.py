"""Ingest prototypes from local folders or GitHub into the database."""

import logging
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from .. import store
from ..config import Settings
from ..db import Connection
from ..manifest.loader import ManifestError
from ..models import AssetFile, Source
from .extract import extract_from_directory
from .github import GitHubClient, GitHubError, parse_github_url

log = logging.getLogger(__name__)


def ingest_local(conn: Connection, repo_dir: Path, settings: Settings) -> str:
    extracted = extract_from_directory(repo_dir)
    source = Source(kind="local", url=None, extracted_at=datetime.now(UTC))
    _save(conn, extracted, source)
    return extracted.manifest.id


def ingest_github(
    conn: Connection, github_url: str, settings: Settings, *, force: bool = False
) -> tuple[str, bool]:
    """Ingest a GitHub repo. Returns (prototype id, whether anything changed).

    Skips the download when the stored commit SHA is already the latest, unless `force`.
    """
    ref = parse_github_url(github_url)
    client = GitHubClient(settings.github_token, settings.max_repo_bytes)
    try:
        sha = client.latest_commit_sha(ref)
        existing = _find_by_url(conn, ref.canonical_url)
        if existing and existing[1] == sha and not force:
            return existing[0], False

        with tempfile.TemporaryDirectory() as tmp:
            repo_dir = client.download(ref, sha, Path(tmp))
            if ref.subdir:
                repo_dir = repo_dir / ref.subdir
                if not repo_dir.is_dir():
                    raise GitHubError(f"folder not found in repository: {ref.subdir}")
            extracted = extract_from_directory(repo_dir)
            prototype_id = extracted.manifest.id

            owner = store.get_source(conn, prototype_id)
            if owner and owner.url != ref.canonical_url:
                used_by = owner.url or "a local seed"
                raise ManifestError([f"prototype id '{prototype_id}' is already used by {used_by}"])

            source = Source(
                kind="github",
                url=ref.canonical_url,
                commit_sha=sha,
                extracted_at=datetime.now(UTC),
            )
            _save(conn, extracted, source)
            return prototype_id, True
    finally:
        client.close()


def seed_local_prototypes(conn: Connection, settings: Settings) -> list[str]:
    """Ingest every folder in `settings.seed_dir` that contains a showroom.yaml."""
    if not settings.seed_dir or not settings.seed_dir.is_dir():
        return []
    ingested = []
    for folder in sorted(p for p in settings.seed_dir.iterdir() if p.is_dir()):
        try:
            ingested.append(ingest_local(conn, folder, settings))
        except ManifestError as exc:
            log.warning("Skipping seed prototype %s: %s", folder.name, exc)
    return ingested


def _find_by_url(conn: Connection, url: str) -> tuple[str, str | None] | None:
    row = conn.execute(
        "SELECT id, commit_sha FROM prototypes WHERE source_url = ?", (url,)
    ).fetchone()
    return (row["id"], row["commit_sha"]) if row else None


def _save(conn: Connection, extracted, source: Source) -> None:
    assets = [AssetFile.from_file(relative, path) for relative, path in extracted.assets]
    store.save_prototype(
        conn, extracted.manifest, extracted.documents, extracted.diagrams, assets, source
    )
