"""Project cards and agent commands for the showroom frontend."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from .. import store
from ..commands import CommandError, issue_command, valid_session_id
from ..models import AgentCommand, NewCommand, Project
from .deps import AdminDep, ConnDep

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


@router.get("/sessions/{session_id}/commands", response_model=list[AgentCommand], tags=["commands"])
def poll_commands(
    session_id: str,
    conn: ConnDep,
    after: Annotated[int, Query(ge=0, description="Last command id already handled")] = 0,
):
    """New agent commands for this visitor session, oldest first.

    Poll e.g. every second with the last seen id. Types and payloads:
    `highlight {ids}`, `filter {topic | null}`, `openDetail {id}`, `startTour {id}`.
    """
    if not valid_session_id(session_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "session_id must be a UUID")
    return store.list_commands(conn, session_id, after)


@router.post(
    "/sessions/{session_id}/commands",
    response_model=AgentCommand,
    status_code=status.HTTP_201_CREATED,
    tags=["commands"],
    dependencies=[AdminDep],
)
def create_command(session_id: str, body: NewCommand, conn: ConnDep):
    """Issue a command to a session. Requires X-Admin-Token.

    For testing and external agents; the agent inside the backend calls
    `showroom.commands.issue_command` directly.
    """
    try:
        return issue_command(conn, session_id, body)
    except CommandError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
