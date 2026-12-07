import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .api import prototypes, visitors
from .config import Settings, get_settings
from .db import connect, init_db
from .ingestion.service import seed_local_prototypes

log = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.assets_dir.mkdir(parents=True, exist_ok=True)
        conn = connect(settings.database_path)
        try:
            init_db(conn)
            seeded = seed_local_prototypes(conn, settings)
            log.info("Seeded local prototypes: %s", seeded or "none")
        finally:
            conn.close()
        yield

    app = FastAPI(title="AI Showroom API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(prototypes.router, prefix="/api")
    app.include_router(visitors.router, prefix="/api")

    @app.middleware("http")
    async def sandbox_assets(request: Request, call_next):
        # Assets come from third-party repos (e.g. SVGs). Opened directly, they must not be
        # able to run scripts on the showroom origin.
        response = await call_next(request)
        if request.url.path.startswith("/api/assets/"):
            response.headers["Content-Security-Policy"] = (
                "sandbox; default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'"
            )
            response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/api/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    settings.assets_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/api/assets", StaticFiles(directory=settings.assets_dir), name="assets")
    return app
