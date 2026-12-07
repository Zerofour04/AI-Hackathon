"""Agent commands: the agent controls one visitor's showroom UI.

Usage from the agent (owner: Alex), inside the backend:

    from showroom.commands import issue_command
    issue_command(conn, session_id, {"type": "highlight", "payload": {"ids": ["invoice-ai"]}})

Commands are validated before they are stored: every referenced project and topic must exist,
so the agent cannot make the UI show something that is not there. The frontend polls
GET /api/sessions/{session_id}/commands?after=<last id>.
"""

import uuid

from pydantic import TypeAdapter, ValidationError

from . import store
from .db import Connection
from .manifest.loader import format_validation_error
from .models import AgentCommand, NewCommand

_command = TypeAdapter(NewCommand)


class CommandError(Exception):
    """The command is invalid. The message can be returned to the agent so it can correct itself."""


def valid_session_id(session_id: str) -> bool:
    try:
        uuid.UUID(session_id)
    except ValueError:
        return False
    return True


def issue_command(conn: Connection, session_id: str, command: dict | NewCommand) -> AgentCommand:
    if not valid_session_id(session_id):
        raise CommandError("session_id must be a UUID")
    try:
        parsed = _command.validate_python(command)
    except ValidationError as exc:
        raise CommandError("; ".join(format_validation_error(e) for e in exc.errors())) from exc

    project_ids = {p.id for p in store.list_projects(conn)}
    payload = parsed.payload.model_dump()
    if parsed.type == "highlight":
        unknown = [i for i in parsed.payload.ids if i not in project_ids]
        if unknown:
            raise CommandError(f"unknown project ids: {unknown} (known: {sorted(project_ids)})")
    elif parsed.type == "filter":
        topic = parsed.payload.topic
        if topic is not None:
            topics = store.list_topics(conn)
            match = next((t for t in topics if t.casefold() == topic.casefold()), None)
            if not match:
                raise CommandError(f"unknown topic '{topic}' (known: {topics})")
            payload = {"topic": match}
    elif parsed.payload.id not in project_ids:
        raise CommandError(
            f"unknown project id '{parsed.payload.id}' (known: {sorted(project_ids)})"
        )

    return store.add_command(conn, session_id, parsed.type, payload)
