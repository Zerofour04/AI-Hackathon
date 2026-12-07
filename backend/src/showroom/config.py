import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Runtime configuration, read from environment variables or backend/.env."""

    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # Postgres connection string (set automatically by the Neon integration on Vercel).
    # If unset, a local SQLite file in `data_dir` is used.
    database_url: str | None = None
    data_dir: Path = BACKEND_DIR / "data"
    # Local prototype folders (each with a showroom.yaml) ingested on startup.
    seed_dir: Path | None = REPO_ROOT / "prototypes"
    # Optional: raises the GitHub rate limit and allows private repos.
    github_token: str | None = None
    # Required for registering/syncing/deleting prototypes (sent as the X-Admin-Token header).
    admin_token: str | None = None
    # Origins allowed to call the API from a browser (the Vite dev server by default).
    cors_origins: list[str] = ["http://localhost:5173"]
    # Harvester for self-service submissions, as "<module>:<function>" (see showroom/harvest.py).
    harvester: str = "showroom.harvest:basic_harvest"
    # Public submissions allowed per IP address and hour, and in total per hour.
    submissions_per_hour: int = 5
    submissions_per_hour_total: int = 100
    # Chat agent as "<module>:<function>", an async generator (see showroom/chat.py).
    agent: str = "showroom.chat:fallback_agent"
    # Chat questions allowed per IP address and hour, and in total per hour.
    # Publish a submitted repository at once if its AI draft has no problems.
    auto_publish: bool = True
    chat_per_hour: int = 60
    chat_per_hour_total: int = 3000
    # Trust X-Forwarded-For / X-Real-IP for the client IP. Only safe behind a proxy that
    # overwrites them, such as Vercel (which sets VERCEL=1 at runtime).
    trust_proxy_headers: bool = bool(os.environ.get("VERCEL"))
    # Upper bound for a downloaded repository tarball.
    max_repo_bytes: int = 50 * 1024 * 1024

    @property
    def sqlite_path(self) -> Path:
        return self.data_dir / "showroom.sqlite3"


@lru_cache
def get_settings() -> Settings:
    return Settings()
