import secrets
import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request

from ..config import Settings
from ..db import connect


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_conn(settings: Annotated[Settings, Depends(get_settings)]) -> Iterator[sqlite3.Connection]:
    conn = connect(settings.database_path)
    try:
        yield conn
    finally:
        conn.close()


def require_admin(
    settings: Annotated[Settings, Depends(get_settings)],
    x_admin_token: Annotated[str | None, Header()] = None,
) -> None:
    """Protect write operations on prototypes. Fails closed if ADMIN_TOKEN is not configured."""
    if not settings.admin_token:
        raise HTTPException(status_code=503, detail="ADMIN_TOKEN is not configured on the server")
    if not (x_admin_token and secrets.compare_digest(x_admin_token, settings.admin_token)):
        raise HTTPException(status_code=401, detail="missing or invalid X-Admin-Token")


SettingsDep = Annotated[Settings, Depends(get_settings)]
ConnDep = Annotated[sqlite3.Connection, Depends(get_conn)]
AdminDep = Depends(require_admin)
