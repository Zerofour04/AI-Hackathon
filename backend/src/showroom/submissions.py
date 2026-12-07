"""Self-service onboarding: anyone submits a GitHub URL, a harvester fills a draft dataset,
the submitting team reviews it and publishes it to the showroom.

Access to a submission is granted by its edit token (returned once on creation).
"""

import hashlib
import hmac
import json
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from pydantic import ValidationError

from . import store
from .db import Connection
from .harvest import Harvester, HarvestError, HarvestResult, is_unconfirmed
from .manifest.loader import format_validation_error
from .manifest.schema import Manifest
from .models import AssetFile, Diagram, Document, Source, SubmissionCreated, SubmissionView

log = logging.getLogger(__name__)


class RateLimitError(Exception):
    pass


class PublishError(Exception):
    def __init__(self, problems: list[str], *, conflict: bool = False):
        super().__init__("; ".join(problems))
        self.problems = problems
        self.conflict = conflict


def create_submission(
    conn: Connection,
    github_url: str,
    harvester: Harvester,
    *,
    client_ip: str,
    ip_secret: str,
    per_hour: int,
    per_hour_total: int,
    auto_publish: bool = False,
) -> SubmissionCreated:
    ip_hash = _hash(client_ip, ip_secret)
    since = (_now() - timedelta(hours=1)).isoformat()
    submission_id = str(uuid.uuid4())
    edit_token = secrets.token_urlsafe(24)
    now = _now().isoformat()

    # Count and reserve the slot in one locked transaction before the (slow) harvest, so
    # parallel requests cannot all pass the limits.
    with conn.transaction(lock="submissions:rate-limit"):
        recent = conn.execute(
            "SELECT COUNT(*) AS n FROM submissions WHERE ip_hash = ? AND created_at > ?",
            (ip_hash, since),
        ).fetchone()["n"]
        if recent >= per_hour:
            raise RateLimitError(f"at most {per_hour} submissions per hour")
        total = conn.execute(
            "SELECT COUNT(*) AS n FROM submissions WHERE created_at > ?", (since,)
        ).fetchone()["n"]
        if total >= per_hour_total:
            raise RateLimitError("too many submissions right now; please try again later")
        conn.execute(
            "INSERT INTO submissions (id, github_url, status, manifest_json, documents_json,"
            " diagrams_json, edit_token_hash, ip_hash, created_at, updated_at)"
            " VALUES (?, ?, 'pending', '{}', '[]', '[]', ?, ?, ?, ?)",
            (submission_id, github_url, _hash(edit_token, ""), ip_hash, now, now),
        )

    result, error = _run_harvester(harvester, github_url)

    with conn.transaction():
        conn.execute(
            "UPDATE submissions SET status = ?, manifest_json = ?, documents_json = ?,"
            " diagrams_json = ?, commit_sha = ?, error = ?, updated_at = ? WHERE id = ?",
            (
                "failed" if error else "draft",
                json.dumps(result.manifest if result else {}),
                _dump_list(result.documents if result else []),
                _dump_list(result.diagrams if result else []),
                result.commit_sha if result else None,
                error,
                _now().isoformat(),
                submission_id,
            ),
        )
        if result:
            conn.executemany(
                "INSERT INTO submission_assets (submission_id, path, media_type, content)"
                " VALUES (?, ?, ?, ?)",
                [(submission_id, a.path, a.media_type, a.content) for a in result.assets],
            )
    view = get_submission(conn, submission_id)
    if auto_publish and view.status == "draft" and not view.problems:
        try:
            view = publish(conn, submission_id)
        except PublishError as exc:
            # e.g. the id is taken by another prototype: keep the draft, the team can fix it
            log.info("auto-publish of %s kept as draft: %s", github_url, exc.problems)
    return SubmissionCreated(**view.model_dump(), edit_token=edit_token)


def check_token(conn: Connection, submission_id: str, token: str | None) -> bool:
    """True if the submission exists and the token matches."""
    row = conn.execute(
        "SELECT edit_token_hash FROM submissions WHERE id = ?", (submission_id,)
    ).fetchone()
    return bool(row and token) and hmac.compare_digest(row["edit_token_hash"], _hash(token, ""))


def get_submission(conn: Connection, submission_id: str) -> SubmissionView:
    row = conn.execute("SELECT * FROM submissions WHERE id = ?", (submission_id,)).fetchone()
    assets = _asset_paths(conn, submission_id)
    manifest = json.loads(row["manifest_json"])
    return SubmissionView(
        id=row["id"],
        github_url=row["github_url"],
        status=row["status"],
        manifest=manifest,
        problems=[] if row["status"] in ("failed", "pending") else validate_draft(manifest, assets),
        error=row["error"],
        prototype_id=row["prototype_id"],
        documents=json.loads(row["documents_json"]),
        diagrams=json.loads(row["diagrams_json"]),
        assets=assets,
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


def update_draft(conn: Connection, submission_id: str, manifest: dict) -> SubmissionView:
    conn.execute(
        "UPDATE submissions SET manifest_json = ?, updated_at = ? WHERE id = ?",
        (json.dumps(manifest), _now().isoformat(), submission_id),
    )
    return get_submission(conn, submission_id)


def publish(conn: Connection, submission_id: str) -> SubmissionView:
    view = get_submission(conn, submission_id)
    if view.status == "failed":
        raise PublishError(["the harvest failed; submit the repository again"])
    if view.status == "pending":
        raise PublishError(["the harvest is still running"])
    if view.problems:
        raise PublishError(view.problems)

    manifest = Manifest.model_validate(view.manifest)
    # A guessed link stays in the draft for the team to confirm or delete; the showroom never
    # shows it, also not after an auto-publish.
    links = [link for link in manifest.links if not is_unconfirmed(link.label)]
    manifest = manifest.model_copy(update={"links": links})
    commit_sha = conn.execute(
        "SELECT commit_sha FROM submissions WHERE id = ?", (submission_id,)
    ).fetchone()["commit_sha"]
    source = Source(kind="github", url=view.github_url, commit_sha=commit_sha, extracted_at=_now())
    assets = _assets(conn, submission_id)

    # The ownership check and the write run in one locked transaction, so two concurrent
    # publishes of the same id cannot both pass the check.
    with conn.transaction(lock=f"prototype:{manifest.id}"):
        existing = conn.execute(
            "SELECT publisher_submission_id FROM prototypes WHERE id = ?", (manifest.id,)
        ).fetchone()
        # Only the submission that published a prototype may update it. Matching the GitHub
        # URL is not enough: anyone can submit a public repository.
        if existing and existing["publisher_submission_id"] != submission_id:
            raise PublishError(
                [f"id '{manifest.id}' is already used by another prototype; choose another id"],
                conflict=True,
            )
        store.save_prototype(
            conn,
            manifest,
            view.documents,
            view.diagrams,
            assets,
            source,
            publisher_submission_id=submission_id,
        )
        conn.execute(
            "UPDATE submissions SET status = 'published', prototype_id = ?, updated_at = ?"
            " WHERE id = ?",
            (manifest.id, _now().isoformat(), submission_id),
        )
    return get_submission(conn, submission_id)


def validate_draft(manifest: dict, asset_paths: list[str]) -> list[str]:
    """Problems that block publishing, in plain language."""
    try:
        parsed = Manifest.model_validate(manifest)
    except ValidationError as exc:
        return [format_validation_error(e) for e in exc.errors()]
    available = set(asset_paths)
    problems = [
        f"steps.{step.id}.image: image not found in the repository: {step.image}"
        for step in parsed.steps
        if step.image and step.image not in available
    ]
    if parsed.preview and parsed.preview not in available:
        problems.append(f"preview: image not found in the repository: {parsed.preview}")
    return problems


def _run_harvester(
    harvester: Harvester, github_url: str
) -> tuple[HarvestResult | None, str | None]:
    try:
        result = harvester(github_url)
        return HarvestResult.model_validate(result), None
    except HarvestError as exc:
        return None, str(exc)
    except Exception:
        log.exception("Harvester crashed for %s", github_url)
        return None, "the harvest failed unexpectedly; please try again later"


def _asset_paths(conn: Connection, submission_id: str) -> list[str]:
    rows = conn.execute(
        "SELECT path FROM submission_assets WHERE submission_id = ? ORDER BY path",
        (submission_id,),
    ).fetchall()
    return [row["path"] for row in rows]


def _assets(conn: Connection, submission_id: str) -> list[AssetFile]:
    rows = conn.execute(
        "SELECT path, media_type, content FROM submission_assets WHERE submission_id = ?",
        (submission_id,),
    ).fetchall()
    return [
        AssetFile(path=r["path"], media_type=r["media_type"], content=bytes(r["content"]))
        for r in rows
    ]


def _dump_list(items: list[Document] | list[Diagram]) -> str:
    return json.dumps([item.model_dump() for item in items])


def _hash(value: str, secret: str) -> str:
    return hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)
