from fastapi import APIRouter, HTTPException, Response, status

from .. import store
from ..ingestion.github import GitHubError
from ..ingestion.service import ingest_github
from ..manifest.loader import ManifestError
from ..manifest.schema import Manifest
from ..models import ContextBundle, PrototypeSummary, RegisterPrototype
from .deps import AdminDep, ConnDep, SettingsDep

router = APIRouter(prefix="/prototypes", tags=["prototypes"])


@router.get("", response_model=list[PrototypeSummary])
def list_prototypes(conn: ConnDep):
    """All registered prototypes, for the prototype switcher."""
    return store.list_prototypes(conn)


@router.post(
    "",
    response_model=PrototypeSummary,
    status_code=status.HTTP_201_CREATED,
    dependencies=[AdminDep],
)
def register_prototype(body: RegisterPrototype, conn: ConnDep, settings: SettingsDep):
    """Register (or refresh) a prototype from its GitHub repository."""
    prototype_id = _ingest(conn, body.github_url, settings, force=True)
    return _summary(conn, prototype_id)


@router.post("/{prototype_id}/sync", response_model=PrototypeSummary, dependencies=[AdminDep])
def sync_prototype(prototype_id: str, conn: ConnDep, settings: SettingsDep):
    """Re-extract a GitHub prototype if its repository has new commits."""
    source = store.get_source(conn, prototype_id)
    if not source:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "prototype not found")
    if source.kind != "github" or not source.url:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "only GitHub prototypes can be synced")
    _ingest(conn, source.url, settings, force=False)
    return _summary(conn, prototype_id)


@router.delete("/{prototype_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[AdminDep])
def delete_prototype(prototype_id: str, conn: ConnDep):
    if not store.delete_prototype(conn, prototype_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "prototype not found")


@router.get("/{prototype_id}", response_model=Manifest)
def get_manifest(prototype_id: str, conn: ConnDep):
    """The prototype's validated showroom.yaml (steps, anchors, demo mode)."""
    manifest = store.get_manifest(conn, prototype_id)
    if not manifest:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "prototype not found")
    return manifest


@router.get("/{prototype_id}/context", response_model=ContextBundle)
def get_context(prototype_id: str, conn: ConnDep):
    """Everything the agent needs: manifest, docs, Mermaid diagrams and source info."""
    bundle = store.get_context(conn, prototype_id)
    if not bundle:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "prototype not found")
    return bundle


def _ingest(conn, github_url: str, settings, *, force: bool) -> str:
    try:
        prototype_id, _changed = ingest_github(conn, github_url, settings, force=force)
    except ManifestError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            {"message": "invalid showroom manifest", "problems": exc.problems},
        ) from exc
    except GitHubError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    return prototype_id


def _summary(conn, prototype_id: str) -> PrototypeSummary:
    return next(p for p in store.list_prototypes(conn) if p.id == prototype_id)


assets_router = APIRouter(tags=["assets"])

# Assets come from third-party repos (e.g. SVGs). Opened directly, they must not be able
# to run scripts on the showroom origin.
ASSET_HEADERS = {
    "Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self' data:; "
    "style-src 'unsafe-inline'",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "public, max-age=300",
}


@assets_router.get("/assets/{prototype_id}/{path:path}")
def get_asset(prototype_id: str, path: str, conn: ConnDep):
    """Captured screenshots, as referenced by `steps[].image` in the manifest."""
    asset = store.get_asset(conn, prototype_id, path)
    if not asset:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "asset not found")
    media_type, content = asset
    return Response(content=content, media_type=media_type, headers=ASSET_HEADERS)
