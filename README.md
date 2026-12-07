# AI Showroom Agent

An AI agent that demos hackathon prototypes in a virtual showroom, answers visitors' follow-up questions
honestly and remembers returning visitors. Each prototype ships a small `showroom.yaml` manifest that the
agent reads.

## The task

We work on the hackathon challenge **"AI Showroom Agent"**:

- Original challenge: [Google Doc](https://docs.google.com/document/d/1ZlHV3YVOawiB7jIwECmJ2A__BzDvr_KrQujWudFYFXc/edit?tab=t.0)
- Copy in this repo: [docs/CHALLENGE.md](docs/CHALLENGE.md)
- Our plan (spec, architecture, API contract, milestones): [docs/PROJECT.md](docs/PROJECT.md)

## Team

| Area | Owner | Folder |
|---|---|---|
| Frontend | Sunny | `frontend/`, `bridge/` |
| Backend / data | Ben | `backend/src/showroom/` (except `agent/`) |
| Agent / OpenAI | Alex | `backend/src/showroom/agent/` |

## Repository

| Folder | Content |
|---|---|
| `backend/` | FastAPI service: ingestion, storage, API, agent. See [backend/README.md](backend/README.md) |
| `frontend/` | React + TypeScript showroom shell (Vite) |
| `prototypes/` | Example prototypes with their manifests and docs |
| `template/` | `showroom.yaml` template for teams that connect a prototype |
| `docs/` | Challenge and project spec |
| `scripts/` | Team tooling, e.g. `git-autopull.sh` |

## Quick start

```bash
cd backend && uv sync && uv run showroom serve --reload   # API on http://localhost:8000
cd frontend && npm install && npm run dev                 # UI on http://localhost:5173
```

More commands and the agent rules: [CLAUDE.md](CLAUDE.md).
