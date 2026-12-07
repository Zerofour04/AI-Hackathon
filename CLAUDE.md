# CLAUDE.md

AI Showroom Agent, a hackathon project. The original challenge is in `docs/CHALLENGE.md`. The full spec is in `docs/PROJECT.md`: read it before making larger changes.

## Language

- The user often writes in German. **Code, comments, commit messages and all documentation are in English.**
- Replies in chat may be in German.

## Team and ownership

| Area | Owner | Folder | Responsibility |
|---|---|---|---|
| Frontend | Sunny | `frontend/`, `bridge/` | Showroom shell, demo pane (live/captured), chat panel, action guard |
| Backend / data | Ben | `backend/showroom/` (except `agent/`) | Store and serve all prototype data; ingestion from GitHub; memory and events storage; REST API |
| Agent / OpenAI | Alex | `backend/showroom/agent/` | Prompts, tool calling, OpenAI integration, evals |

Work inside your own area. Changes to the **interfaces between areas** (API shapes, the context bundle, action format) must be agreed with the other owners and documented in `docs/PROJECT.md`.

### Backend responsibility: data first

The backend's job is to **collect, store and serve enough data** about each prototype that the agent (Alex) can work with it without touching GitHub or files itself.

- **Register a prototype by its GitHub URL.** The backend stores the repo link and extracts from the repo:
  - `showroom.yaml` (validated against the Pydantic schema)
  - `README.md`, `FAQ.md` and other plain-language docs
  - **Mermaid diagrams** found in the docs (e.g. architecture or flow diagrams in ```` ```mermaid ```` blocks), stored as text so the agent can explain the architecture
  - captured material (screenshots/slides) referenced by the manifest
- Store everything in SQLite with the source commit SHA and extraction time, so data can be re-extracted when the repo changes.
- Expose a **context bundle** per prototype, e.g. `GET /prototypes/{id}/context`, that contains everything the agent needs: manifest, docs, diagrams, limits, steps, anchors. This bundle is the handover to the agent: Alex builds the OpenAI calls on top of it, the backend does not call OpenAI for answering questions.
- **Self-service submissions:** anyone submits a GitHub URL (`/api/submissions`); Alex's harvester (`HARVESTER` env var, interface in `backend/src/showroom/harvest.py`) fetches the repo and fills a draft dataset with AI; the team edits and publishes it. See `docs/PROJECT.md` §8.
- Also store visitor memory and events (see `docs/PROJECT.md` §6–7) and expose them to the agent and frontend.

## Stack

- **Frontend:** React + TypeScript (Vite), in `frontend/`.
- **Backend:** FastAPI, Python 3.12, managed with `uv`, in `backend/`.
- **Bridge:** `bridge/showroom-bridge.js`, a small script that prototypes embed; uses Driver.js (MIT).
- **Storage:** SQLite locally and in tests; Postgres (Neon) in production when `DATABASE_URL` is set. Same code via `showroom.db.Connection` (`?` placeholders). Captured screenshots are stored in the database, not on disk.
- **Hosting:** Vercel project `ai-hackathon` with Services (`vercel.json`): `frontend/` as static Vite build, `backend/main.py` as FastAPI function; `/api/*` goes to the backend. Every push to `main` deploys.
- **LLM:** behind an `LLMClient` interface; default is OpenAI tool calling.

## Core rules

- `showroom.yaml` is the contract. Change the Pydantic schema, the template in `template/` and the docs together.
- The agent has a **small, fixed tool set** (`show_step`, `highlight_anchor`, `get_prototype_info`, stretch: `request_handover`, `recommend_prototypes`). Don't add tools casually.
- The frontend **executes only actions whose IDs exist in the manifest**. Never bypass this guard.
- The agent answers only from manifest, README, FAQ and visitor memory, and states limits openly. No invented features.
- Visitor memory requires consent and must be fully deletable.
- No Shepherd.js or Intro.js (AGPL). No Neo4j, multi-agent setups or autonomous browser control in the MVP.
- Keep it simple: hackathon scope, a working demo first, then extras.

## Commands

Frontend (`cd frontend`):

- `npm run dev`: dev server on `http://localhost:5173`; `/api/*` is proxied to FastAPI on `localhost:8000`
- `npm run build`: type check + production build
- `npm run lint`: oxlint

Frontend dependencies: React 19, Tailwind CSS v4 (Vite plugin), `zod` (validate manifests/actions from the backend), `react-markdown` (render agent messages).

Backend (`cd backend`):

- `uv sync`: install dependencies
- `uv run showroom serve --reload`: API on `http://localhost:8000`, docs at `/api/docs`; seeds `prototypes/*` on startup
- `uv run showroom validate <folder>`: check a prototype's `showroom.yaml`
- `uv run showroom eval <folder>`: ask the agent the prototype's `evals.yaml` questions and check the answers
- `uv run pytest` / `uv run ruff check .` / `uv run ruff format .`; set `TEST_DATABASE_URL` to also run the API tests against Postgres (drops the showroom tables there)

Backend layout (`backend/src/showroom/`): `manifest/` (schema, loader), `ingestion/` (GitHub tarball download, extraction of docs, Mermaid and assets; supports monorepo folders via `/tree/<branch>/<folder>`), `db.py` (SQLite/Postgres), `store.py` (data access), `models.py` (API models incl. `ContextBundle`), `api/` (routes), `agent/` (Alex). All routes live under `/api`; captured images are served at `/api/assets/{prototype_id}/{path}`.

## Team sync (auto-pull)

`scripts/git-autopull.sh` fetches, then fast-forwards the checked-out branch to its upstream, like `git pull --ff-only`. It never merges or rebases, and never replaces local, untracked or ignored files: if a pull is not safe, it logs the reason and changes nothing.

- Install (Linux and macOS): `scripts/git-autopull.sh install`. Other cron lines stay. After you move the repo, run it again and delete the old line.
- Log: `~/.cache/git-autopull/AI-Hackathon.log` (named after the repo folder), only pulls and failures.
- Check auth the way cron runs it (a prompt means that cron fails): `env -i HOME="$HOME" PATH=/usr/bin:/bin /bin/sh scripts/git-autopull.sh "$PWD"`
- Stop: `crontab -e` and delete the line.
- Cron has no ssh-agent: an SSH key with a passphrase fails. Use a key without a passphrase, or HTTPS with a credential helper.
- macOS may block cron for repos under Desktop, Documents or Downloads. Then give `/usr/sbin/cron` Full Disk Access, or move the repo.
- For agents: while the cron line is installed, the checked-out branch can fast-forward in the background.
