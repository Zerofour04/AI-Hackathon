from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Runtime configuration, read from environment variables or backend/.env."""

    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # Where SQLite and extracted assets live. Mount a persistent volume here in production.
    data_dir: Path = BACKEND_DIR / "data"
    # Local prototype folders (each with a showroom.yaml) ingested on startup.
    seed_dir: Path | None = REPO_ROOT / "prototypes"
    # Optional: raises the GitHub rate limit and allows private repos.
    github_token: str | None = None
    # Required for registering/syncing/deleting prototypes (sent as the X-Admin-Token header).
    admin_token: str | None = None
    # Origins allowed to call the API from a browser (the Vite dev server by default).
    cors_origins: list[str] = ["http://localhost:5173"]
    # Upper bound for a downloaded repository tarball.
    max_repo_bytes: int = 50 * 1024 * 1024

    @property
    def database_path(self) -> Path:
        return self.data_dir / "showroom.sqlite3"

    @property
    def assets_dir(self) -> Path:
        return self.data_dir / "assets"


@lru_cache
def get_settings() -> Settings:
    return Settings()
