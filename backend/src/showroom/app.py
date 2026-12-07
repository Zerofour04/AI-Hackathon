import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import chat, demos, projects, prototypes, submissions, visitors
from .config import Settings, get_settings
from .db import connect
from .ingestion.service import seed_local_prototypes

log = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        conn = connect(settings.database_url, settings.sqlite_path)
        try:
            conn.init_schema()
            seeded = seed_local_prototypes(conn, settings)
            log.info("Seeded local prototypes: %s", seeded or "none")
        finally:
            conn.close()
        yield

    # Docs live under /api because on Vercel only /api/* is routed to the backend.
    app = FastAPI(
        title="AI Showroom API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.settings = settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(prototypes.router, prefix="/api")
    app.include_router(prototypes.assets_router, prefix="/api")
    app.include_router(chat.router, prefix="/api")
    app.include_router(projects.router, prefix="/api")
    app.include_router(demos.router, prefix="/api")
    app.include_router(submissions.router, prefix="/api")
    app.include_router(visitors.router, prefix="/api")

    @app.get("/api/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
