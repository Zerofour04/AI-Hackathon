from fastapi import APIRouter, HTTPException, status

from .. import store
from ..models import CreateEvent, CreateVisitor, Memory, UpdateMemory, Visitor
from .deps import ConnDep

router = APIRouter(tags=["visitors"])


@router.post("/visitors", response_model=Visitor, status_code=status.HTTP_201_CREATED)
def create_visitor(body: CreateVisitor, conn: ConnDep):
    """Create an anonymous visitor. Only allowed after explicit consent."""
    if not body.consent:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "consent is required")
    return store.create_visitor(conn)


@router.delete("/visitors/{visitor_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_visitor(visitor_id: str, conn: ConnDep):
    """'Delete my data': removes the visitor, their memory and their events."""
    if not store.delete_visitor(conn, visitor_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "visitor not found")


@router.get("/visitors/{visitor_id}/memory", response_model=Memory)
def get_memory(visitor_id: str, conn: ConnDep):
    _ensure_visitor(conn, visitor_id)
    return store.get_memory(conn, visitor_id)


@router.put("/visitors/{visitor_id}/memory", response_model=Memory)
def put_memory(visitor_id: str, body: UpdateMemory, conn: ConnDep):
    """Replace the visitor's memory summary (written by the agent)."""
    _ensure_visitor(conn, visitor_id)
    return store.set_memory(conn, visitor_id, body.summary)


@router.post("/events", status_code=status.HTTP_204_NO_CONTENT, tags=["events"])
def create_event(body: CreateEvent, conn: ConnDep):
    if body.visitor_id and not store.visitor_exists(conn, body.visitor_id):
        body = body.model_copy(update={"visitor_id": None})
    store.add_event(conn, body)


def _ensure_visitor(conn, visitor_id: str) -> None:
    if not store.visitor_exists(conn, visitor_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "visitor not found")
