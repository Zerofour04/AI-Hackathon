"""Project cards for the showroom frontend."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from .. import store
from ..models import Project
from .deps import ConnDep

router = APIRouter(tags=["projects"])


@router.get("/projects", response_model=list[Project])
def list_projects(
    conn: ConnDep,
    topic: Annotated[str | None, Query(description="Only projects with this topic")] = None,
):
    """All published projects as cards: id, title, topic, size, goal, challenges, learnings,
    links, contacts."""
    return store.list_projects(conn, topic)


@router.get("/projects/{project_id}", response_model=Project)
def get_project(project_id: str, conn: ConnDep):
    manifest = store.get_manifest(conn, project_id)
    if not manifest:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    return Project.from_manifest(manifest)


@router.get("/topics", response_model=list[str])
def list_topics(conn: ConnDep):
    """All topics of published projects, e.g. for filter buttons."""
    return store.list_topics(conn)
