import json
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

from .. import submissions
from ..harvest import Harvester, load_harvester
from ..ingestion.github import GitHubError, parse_github_url
from ..models import CreateSubmission, SubmissionCreated, SubmissionView, UpdateSubmission
from .deps import ConnDep, SettingsDep

router = APIRouter(prefix="/submissions", tags=["submissions"])

MAX_DRAFT_BYTES = 200_000


def get_harvester(request: Request, settings: SettingsDep) -> Harvester:
    # Tests may inject a harvester via app.state.harvester.
    return getattr(request.app.state, "harvester", None) or load_harvester(settings.harvester)


def client_ip(request: Request, trust_proxy_headers: bool) -> str:
    if trust_proxy_headers:
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip.strip()
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else ""


@router.post("", response_model=SubmissionCreated, status_code=status.HTTP_201_CREATED)
def create_submission(
    body: CreateSubmission,
    request: Request,
    conn: ConnDep,
    settings: SettingsDep,
    harvester: Annotated[Harvester, Depends(get_harvester)],
):
    """Submit a GitHub repository. Public; limited per IP.

    The harvester fills a draft dataset. With `AUTO_PUBLISH` (default on) a draft without
    problems is published at once: the response has status `published` and `prototype_id`.
    The response contains the `edit_token` (shown only once) needed to view, edit and
    publish the submission. If the
    harvest fails, the submission is returned with status `failed` and an `error`.
    """
    try:
        github_url = parse_github_url(body.github_url).canonical_url
    except GitHubError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    try:
        return submissions.create_submission(
            conn,
            github_url,
            harvester,
            client_ip=client_ip(request, settings.trust_proxy_headers),
            ip_secret=settings.admin_token or "showroom",
            per_hour=settings.submissions_per_hour,
            per_hour_total=settings.submissions_per_hour_total,
            auto_publish=settings.auto_publish,
        )
    except submissions.RateLimitError as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, str(exc)) from exc


def require_edit_token(
    submission_id: str,
    conn: ConnDep,
    x_edit_token: Annotated[str | None, Header()] = None,
) -> str:
    if not submissions.check_token(conn, submission_id, x_edit_token):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "submission not found")
    return submission_id


EditableSubmission = Annotated[str, Depends(require_edit_token)]


@router.get("/{submission_id}", response_model=SubmissionView)
def get_submission(submission_id: EditableSubmission, conn: ConnDep):
    """The draft with its validation problems. Requires X-Edit-Token."""
    return submissions.get_submission(conn, submission_id)


@router.put("/{submission_id}", response_model=SubmissionView)
def update_submission(submission_id: EditableSubmission, body: UpdateSubmission, conn: ConnDep):
    """Replace the draft dataset with the team's edited version. Requires X-Edit-Token."""
    if len(json.dumps(body.manifest)) > MAX_DRAFT_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "draft is too large")
    if submissions.get_submission(conn, submission_id).status in ("failed", "pending"):
        raise HTTPException(status.HTTP_409_CONFLICT, "the draft is not editable")
    return submissions.update_draft(conn, submission_id, body.manifest)


@router.post("/{submission_id}/publish", response_model=SubmissionView)
def publish_submission(submission_id: EditableSubmission, conn: ConnDep):
    """Validate the draft and publish it to the showroom. Requires X-Edit-Token.

    Publishing again after edits updates the published prototype.
    """
    try:
        return submissions.publish(conn, submission_id)
    except submissions.PublishError as exc:
        code = status.HTTP_409_CONFLICT if exc.conflict else status.HTTP_422_UNPROCESSABLE_CONTENT
        raise HTTPException(
            code, {"message": "the draft cannot be published", "problems": exc.problems}
        ) from exc
