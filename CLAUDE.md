# CLAUDE.md

AI Showroom Agent, a hackathon project. The full spec is in `docs/PROJECT.md`: read it before making larger changes.

## Language

- The user often writes in German. **Code, comments, commit messages and all documentation are in English.**
- Replies in chat may be in German.

## Stack

- **Frontend:** React + TypeScript (Vite), in `frontend/`.
- **Backend:** FastAPI, Python 3.12, managed with `uv`, in `backend/`.
- **Bridge:** `bridge/showroom-bridge.js`, a small script that prototypes embed; uses Driver.js (MIT).
- **Storage:** SQLite (visitor memory, events).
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

Backend: _filled in once scaffolded._
