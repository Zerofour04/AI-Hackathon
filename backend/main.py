"""Vercel entrypoint (see vercel.json, service "backend"). Locally use `uv run showroom serve`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from showroom.app import create_app  # noqa: E402

app = create_app()
