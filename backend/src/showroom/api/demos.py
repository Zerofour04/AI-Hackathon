"""Demo material per prototype: links (YouTube, Loom, Google Slides, live URL) and uploaded files.

Adding and deleting requires the admin token or the edit token of the submission that
published the prototype.
"""

import secrets
from pathlib import PurePosixPath
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Response, UploadFile
from fastapi import status as http

from .. import store, submissions
from ..models import AssetFile, CreateDemo, Demo, DemoKind
from .deps import ConnDep, SettingsDep

router = APIRouter(tags=["demos"])

MAX_DEMOS_PER_PROTOTYPE = 30
# Vercel Function requests are limited to 4.5 MB; larger videos should be linked instead.
MAX_UPLOAD_BYTES = 4 * 1024 * 1024

# Allowed uploads per kind: extension -> (media type, file signatures)
UPLOAD_TYPES: dict[str, dict[str, tuple[str, tuple[bytes, ...]]]] = {
    "screenshot": {
        ".png": ("image/png", (b"\x89PNG\r\n\x1a\n",)),
        ".jpg": ("image/jpeg", (b"\xff\xd8\xff",)),
        ".jpeg": ("image/jpeg", (b"\xff\xd8\xff",)),
        ".webp": ("image/webp", (b"RIFF",)),
        ".gif": ("image/gif", (b"GIF87a", b"GIF89a")),
    },
    "video": {
        ".mp4": ("video/mp4", ()),  # checked separately: "ftyp" at offset 4
        ".webm": ("video/webm", (b"\x1a\x45\xdf\xa3",)),
    },
    "slides": {
        ".pdf": ("application/pdf", (b"%PDF-",)),
        ".pptx": (
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            (b"PK\x03\x04",),
        ),
    },
}

# Uploaded files are served from the showroom origin: never let them run scripts there.
FILE_HEADERS = {
    "Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self' data:; "
    "media-src 'self'; style-src 'unsafe-inline'",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "public, max-age=300",
}


def require_prototype_editor(
    prototype_id: str,
    conn: ConnDep,
    settings: SettingsDep,
    x_admin_token: Annotated[str | None, Header()] = None,
    x_edit_token: Annotated[str | None, Header()] = None,
) -> str:
    """Admin, or the team whose submission published this prototype."""
    row = conn.execute(
        "SELECT publisher_submission_id FROM prototypes WHERE id = ?", (prototype_id,)
    ).fetchone()
    if not row:
        raise HTTPException(http.HTTP_404_NOT_FOUND, "prototype not found")
    if (
        settings.admin_token
        and x_admin_token
        and secrets.compare_digest(x_admin_token, settings.admin_token)
    ):
        return prototype_id
    publisher = row["publisher_submission_id"]
    if publisher and submissions.check_token(conn, publisher, x_edit_token):
        return prototype_id
    raise HTTPException(http.HTTP_401_UNAUTHORIZED, "missing or invalid X-Edit-Token")


EditablePrototype = Annotated[str, Depends(require_prototype_editor)]


@router.get("/prototypes/{prototype_id}/demos", response_model=list[Demo])
def list_demos(prototype_id: str, conn: ConnDep):
    """All demo material of a prototype, in display order."""
    if not store.get_source(conn, prototype_id):
        raise HTTPException(http.HTTP_404_NOT_FOUND, "prototype not found")
    return store.list_demos(conn, prototype_id)


@router.post(
    "/prototypes/{prototype_id}/demos", response_model=Demo, status_code=http.HTTP_201_CREATED
)
def add_demo_link(prototype_id: EditablePrototype, body: CreateDemo, conn: ConnDep):
    """Add a link, e.g. a YouTube/Loom video, Google Slides or the live app.

    Requires X-Admin-Token or the X-Edit-Token of the publishing submission.
    """
    _check_limits(conn, prototype_id, body.step_id)
    return store.add_demo(conn, prototype_id, body)


@router.post(
    "/prototypes/{prototype_id}/demos/upload",
    response_model=Demo,
    status_code=http.HTTP_201_CREATED,
)
def add_demo_file(
    prototype_id: EditablePrototype,
    conn: ConnDep,
    file: Annotated[UploadFile, File(description="png/jpg/webp/gif, mp4/webm, pdf/pptx")],
    kind: Annotated[DemoKind, Form()],
    title: Annotated[str, Form(min_length=1, max_length=200)],
    description: Annotated[str | None, Form(max_length=2000)] = None,
    step_id: Annotated[str | None, Form()] = None,
):
    """Upload a screenshot, a short video or slides (max. 4 MB; link larger videos).

    Requires X-Admin-Token or the X-Edit-Token of the publishing submission.
    """
    _check_limits(conn, prototype_id, step_id)
    allowed = UPLOAD_TYPES.get(kind)
    if not allowed:
        raise HTTPException(http.HTTP_400_BAD_REQUEST, f"'{kind}' demos must be links")

    extension = PurePosixPath(file.filename or "").suffix.lower()
    if extension not in allowed:
        raise HTTPException(
            http.HTTP_400_BAD_REQUEST,
            f"for '{kind}' allowed file types are: {', '.join(sorted(allowed))}",
        )
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            http.HTTP_413_CONTENT_TOO_LARGE, "file is larger than 4 MB; add it as a link instead"
        )
    media_type, signatures = allowed[extension]
    if not _matches_signature(content, extension, signatures):
        raise HTTPException(http.HTTP_400_BAD_REQUEST, f"file is not a valid {extension} file")

    demo = {"kind": kind, "title": title, "description": description, "step_id": step_id}
    asset = AssetFile(path=f"demo{extension}", media_type=media_type, content=content)
    return store.add_demo(conn, prototype_id, demo, file=asset)


@router.delete("/prototypes/{prototype_id}/demos/{demo_id}", status_code=http.HTTP_204_NO_CONTENT)
def delete_demo(prototype_id: EditablePrototype, demo_id: int, conn: ConnDep):
    """Requires X-Admin-Token or the X-Edit-Token of the publishing submission."""
    if not store.delete_demo(conn, prototype_id, demo_id):
        raise HTTPException(http.HTTP_404_NOT_FOUND, "demo not found")


@router.get("/demos/{demo_id}/file")
def get_demo_file(demo_id: int, conn: ConnDep):
    """An uploaded demo file (`file_url` of a demo)."""
    found = store.get_demo_file(conn, demo_id)
    if not found:
        raise HTTPException(http.HTTP_404_NOT_FOUND, "file not found")
    media_type, content = found
    headers = dict(FILE_HEADERS)
    if media_type.startswith("application/vnd.openxmlformats"):
        headers["Content-Disposition"] = f'attachment; filename="demo-{demo_id}.pptx"'
    return Response(content=content, media_type=media_type, headers=headers)


def _check_limits(conn, prototype_id: str, step_id: str | None) -> None:
    if store.count_demos(conn, prototype_id) >= MAX_DEMOS_PER_PROTOTYPE:
        raise HTTPException(
            http.HTTP_409_CONFLICT, f"at most {MAX_DEMOS_PER_PROTOTYPE} demos per prototype"
        )
    if step_id:
        manifest = store.get_manifest(conn, prototype_id)
        step_ids = {s.id for s in manifest.steps} if manifest else set()
        if step_id not in step_ids:
            raise HTTPException(
                http.HTTP_400_BAD_REQUEST,
                f"unknown step '{step_id}' (steps: {', '.join(sorted(step_ids))})",
            )


def _matches_signature(content: bytes, extension: str, signatures: tuple[bytes, ...]) -> bool:
    if extension == ".mp4":
        return content[4:8] == b"ftyp"
    if extension == ".webp":
        return content.startswith(b"RIFF") and content[8:12] == b"WEBP"
    return any(content.startswith(signature) for signature in signatures)
