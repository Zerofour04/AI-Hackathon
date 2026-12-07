# Showroom backend

FastAPI service that ingests prototypes (from GitHub or local folders), stores their manifest, docs,
Mermaid diagrams and screenshots in SQLite, and serves them to the showroom frontend and the agent.

```bash
uv sync
uv run showroom serve --reload            # http://localhost:8000/api/docs
uv run showroom validate ../prototypes/invoice-ai
uv run pytest
```

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/prototypes` | List prototypes |
| POST | `/api/prototypes` | Register from `{"github_url": ...}` (needs `X-Admin-Token` if `ADMIN_TOKEN` is set) |
| POST | `/api/prototypes/{id}/sync` | Re-extract if the repo has new commits |
| DELETE | `/api/prototypes/{id}` | Remove a prototype |
| GET | `/api/prototypes/{id}` | Validated manifest |
| GET | `/api/prototypes/{id}/context` | Context bundle for the agent: manifest, docs, diagrams, source |
| GET | `/api/assets/{id}/{path}` | Captured screenshots (stored in the database) |
| POST | `/api/visitors` | Create a visitor (`{"consent": true}` required) |
| DELETE | `/api/visitors/{id}` | Delete a visitor with memory and events |
| GET/PUT | `/api/visitors/{id}/memory` | Read / replace the visitor's memory summary |
| POST | `/api/events` | Log an event |

Prototypes in a monorepo can be registered with a folder URL, e.g.
`https://github.com/Zerofour04/AI-Hackathon/tree/main/prototypes/invoice-ai`.

Storage: SQLite in `data/` by default, Postgres when `DATABASE_URL` is set (production on Vercel).
Configuration: see `.env.example`. Vercel entrypoint: `main.py`.
