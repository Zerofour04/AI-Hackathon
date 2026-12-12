<div align="center">

# AI Showroom Agent

**An AI agent that demos any hackathon prototype, answers follow-up questions honestly and remembers returning visitors**

[![React](https://img.shields.io/badge/React-19-61DAFB?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-7-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Python_3.12-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![OpenAI](https://img.shields.io/badge/OpenAI-Tool_Calling-412991?style=for-the-badge&logo=openai&logoColor=white)](https://platform.openai.com/)
[![Vercel](https://img.shields.io/badge/Vercel-Services-000000?style=for-the-badge&logo=vercel&logoColor=white)](https://vercel.com/)

• [Live Showroom](https://ai-hackathon-ashy-five.vercel.app/) • [API Docs](https://ai-hackathon-ashy-five.vercel.app/api/docs) • [Challenge](docs/CHALLENGE.md) • [Project Spec](docs/PROJECT.md) •

</div>

---

## Table of Contents

- [The Challenge](#the-challenge)
- [Our Answer](#our-answer)
- [Jury Criteria](#jury-criteria)
- [How It Works](#how-it-works)
  - [The Contract: `showroom.yaml`](#the-contract-showroomyaml)
  - [Live or Captured Demo](#live-or-captured-demo)
  - [Self-Service Submissions](#self-service-submissions)
  - [The Agent](#the-agent)
  - [Honesty Rules](#honesty-rules)
  - [Visitor Memory](#visitor-memory)
- [Architecture Overview](#architecture-overview)
- [Tech Stack](#tech-stack)
- [Quick Start](#quick-start)
- [Connect Your Prototype](#connect-your-prototype)
- [Project Structure](#project-structure)
- [API Endpoints](#api-endpoints)
- [Evals](#evals)
- [Deployment](#deployment)
- [Team](#team)
- [Roadmap](#roadmap)

---

## The Challenge

The hackathon produces many prototypes that the community wants to show to companies in a **virtual showroom**.
No team can be present at every demo, so **every prototype has to explain itself**.
The full task is in [docs/CHALLENGE.md](docs/CHALLENGE.md).

The problem has three parts:

| Problem | What goes wrong today |
| --- | --- |
| **Every prototype looks different** | There is no shared way to present an app |
| **Walkthroughs are rigid** | A scripted tour has no answer to "Does this also work with our SAP data?" |
| **Interest fizzles out** | The showroom never learns what a visitor asked; the next visit starts from scratch |

The market (Driver.js, WalkMe, Navattic, Storylane, AI demo agents …) solves the opposite case: **one** product, many
users. We need **many prototypes, one showroom**, with a shared contract, memory and self-hosting.

---

## Our Answer

1. **A showroom shell**: a space view where every prototype is a planet, a demo pane and an agent chat panel.
2. **A showroom agent**: reads a prototype's manifest and docs, walks visitors through the demo, answers
   unplanned questions and states limits openly.
3. **A shared contract**: one `showroom.yaml` per prototype, validated by a CLI. Or no work at all: paste a
   GitHub URL and an AI harvester drafts the manifest from the repo's docs.

### "Showroom-ready by design"

The challenge proposes seven design principles. This is how we implement them:

| # | Principle | Implementation |
| --- | --- | --- |
| 1 | Showroom manifest | `showroom.yaml` with a Pydantic schema and `showroom validate` |
| 2 | Stable anchors | `data-tour="…"` attributes (live) or tagged screenshots with highlight regions (captured) |
| 3 | Demo mode with sample data | `demo.url` with `?demo=1`, optional `reset_url` |
| 4 | Readable by agents | README, FAQ and Mermaid diagrams are extracted and served as a context bundle |
| 5 | Honest about limits | `limits` is required (at least one); the agent quotes them instead of guessing |
| 6 | Measurable | `POST /api/events`: `step_viewed`, `question_asked`, `limit_stated`, `drop_off`, … |
| 7 | Consistent shell | Same frame, tour view and agent panel for every prototype |

---

## Jury Criteria

Our definition of done ([PROJECT.md §1](docs/PROJECT.md#1-goal)):

| Question from the jury | How we address it |
| --- | --- |
| Can an outside visitor understand a prototype in **under 5 minutes** without the team? | Guided tour with 3–5 steps, highlights, diagrams and a chat for follow-up questions |
| Does the agent answer **unplanned questions** correctly and **state limits honestly**? | Answers only from manifest, docs and memory; limits quoted word for word; eval suite per prototype |
| How much effort does it take another team to **connect its prototype**? | Paste a GitHub URL (AI draft, auto-publish) or add one `showroom.yaml` |
| Does the agent **remember the first visit**, and can that be **deleted**? | Consent-based visitor memory; "Delete my data" removes visitor, memory and events |

---

## How It Works

### The Contract: `showroom.yaml`

Each prototype ships a small manifest in its repo. It is the only thing the showroom needs:

```yaml
schema_version: 1
id: invoice-ai
name: Invoice AI
status: prototype            # prototype | pilot (never "product")
one_liner: Extracts line items from PDF invoices and flags anomalies.
problem: Accounts payable teams spend hours typing invoice data by hand.
audience: [finance teams, controllers]

demo:
  mode: live                 # live | captured
  url: https://invoice-ai.example.org/?demo=1

anchors:
  - id: cost-summary
    description: Total costs and anomaly flags

steps:                       # 3 to 5 core demo steps
  - id: costs
    title: See costs and anomalies
    explanation: Unusual amounts compared to past invoices are flagged.
    anchor: cost-summary

limits:                      # what the prototype CANNOT do
  - No ERP integration (SAP, DATEV) yet; export is CSV only.

docs:
  readme: README.md
  faq: FAQ.md
```

Template: [template/showroom.yaml](template/showroom.yaml). The schema, the template and the docs always change together.

### Live or Captured Demo

The challenge leaves it open how the agent works with a prototype. We support both:

| Mode | Demo source | Highlighting | Effort for the team |
| --- | --- | --- | --- |
| **Live** | Running app in an iframe | Shell sends the anchor id via `postMessage`; `showroom-bridge.js` highlights it with Driver.js (MIT) | One script tag + `data-tour` attributes |
| **Captured** | Screenshots, slides, recordings | Shell draws highlight regions (relative coordinates 0–1) over the image | None in the app itself |

Example prototypes: [`prototypes/invoice-ai`](prototypes/invoice-ai) (live) and
[`prototypes/meeting-notes`](prototypes/meeting-notes) (captured).

### Self-Service Submissions

Anyone can add a prototype with just its GitHub URL:

```mermaid
sequenceDiagram
    autonumber
    participant Team
    participant UI as Showroom UI
    participant API as Backend
    participant GH as GitHub
    participant AI as OpenAI

    Team->>UI: Paste GitHub URL
    UI->>API: POST /api/submissions {github_url}
    API->>GH: Download repo tarball (anonymous)
    alt Repo has a valid showroom.yaml
        API->>API: Use it as is (no AI)
    else No manifest
        API->>AI: Draft manifest from README, FAQ, docs,<br/>Mermaid diagrams and images
        AI-->>API: Draft with an exact doc quote per claim
    end
    API->>API: Validate draft
    alt No problems (AUTO_PUBLISH)
        API-->>UI: status: published
    else Problems
        API-->>UI: status: draft + problems + edit_token
        Team->>UI: Edit and publish
    end
```

The harvester only keeps facts it can quote from the docs. A text without evidence becomes "Not documented yet".

### The Agent

A single agent with a **small, fixed tool set** (no multi-agent setup, no autonomous browser control):

| Tool | Purpose |
| --- | --- |
| `filter_topic(topic)` | Zoom the space view to one topic |
| `open_project(id)` | Open a prototype's detail panel |
| `highlight_projects(ids)` | Light up matching prototypes (concierge) |
| `start_tour(id, step_id?)` | Start the guided tour |
| `show_step(step_id)` | Go to a demo step |
| `highlight_anchor(anchor_id)` | "Where do I see the costs?" → highlight that element |
| `show_diagram(index)` | Show an architecture diagram full screen |
| `close_detail()`, `end_tour()`, `close_diagram()` | Close views |
| `get_prototype_info()` | Structured manifest data |

Every action passes **two guards**: the backend drops commands with ids that are not in the manifest
(`CommandGuard`), and the frontend runs each command through `guardCommand` again before executing it.

```mermaid
sequenceDiagram
    autonumber
    participant V as Visitor
    participant FE as Frontend
    participant BE as Backend (/api/chat)
    participant AG as Agent
    participant LLM as OpenAI

    V->>FE: "Where do I see the costs?"
    FE->>BE: POST /api/chat {prototype_id, messages, demo_state}
    BE->>BE: Load catalog, context bundle, memory
    BE->>AG: run_agent(...)
    AG->>LLM: Context + tools
    LLM-->>AG: highlight_anchor("cost-summary")
    AG->>AG: Anchor exists in manifest? ✓
    AG-->>BE: TextDelta + command
    BE->>BE: CommandGuard: drop unknown ids
    BE-->>FE: SSE: event: text / event: action
    FE->>FE: guardCommand ✓ → highlight
    FE-->>V: Answer + highlighted element
```

Limits per turn: at most 4 tool rounds and 60 s; each model call has a 30 s timeout and 1 retry.

### Honesty Rules

- Answer **only** from manifest, README, FAQ and visitor memory.
- If the answer is not there, say so ("X is not covered in the documentation") and offer a handover to the team.
- When a question touches a listed limit, state the limit in the words of the manifest.
- Never describe a prototype as a finished product.

### Visitor Memory

```mermaid
stateDiagram-v2
    [*] --> anonymous: First visit
    anonymous --> consented: Visitor gives consent
    consented --> remembered: Agent stores a short summary<br/>(prototypes seen, questions, interests)
    remembered --> remembered: Return visit: "Last time you asked about SAP…"
    remembered --> [*]: "Delete my data" / "forget me"
    anonymous --> [*]: No consent: nothing stored
```

- Anonymous visitor ID, created only **after consent**.
- No names or emails, unless the visitor enters them for a handover.
- `DELETE /api/visitors/{id}` removes visitor, memory and events completely.

---

## Architecture Overview

```mermaid
flowchart TB
    subgraph client["Browser"]
        Shell["React shell<br/>━━━━━━━━━━━━━━<br/>• Space view (planets)<br/>• Tour: live / captured<br/>• Chat panel + guardCommand"]
        Proto["Live prototype (iframe)<br/>showroom-bridge.js + Driver.js"]
    end

    subgraph vercel["Vercel"]
        API["FastAPI backend<br/>━━━━━━━━━━━━━━<br/>• Manifest schema + validator<br/>• Ingestion (GitHub)<br/>• Chat (SSE) + CommandGuard<br/>• Memory + events"]
        Agent["Agent<br/>tool calling, harvester"]
        DB[("Postgres (Neon)<br/>SQLite locally<br/>━━━━━━━━━━━━━━<br/>manifests, docs, diagrams,<br/>screenshots, memory, events")]
    end

    subgraph external["External services"]
        GH["GitHub<br/>prototype repos"]
        OAI["OpenAI<br/>Responses API"]
    end

    Shell <-->|"/api/* · SSE"| API
    Shell -->|postMessage| Proto
    API <--> Agent
    API <--> DB
    API --> GH
    Agent <--> OAI
```

### Context Bundle

The backend collects everything the agent needs; the agent never touches GitHub or files itself.
`GET /api/prototypes/{id}/context` returns:

| Part | Source |
| --- | --- |
| Manifest | `showroom.yaml` (validated) |
| Documents | `README.md`, `FAQ.md` and other plain-language docs |
| Diagrams | ```` ```mermaid ```` blocks found in the docs |
| Demo material | Videos, slides, screenshots, links |
| Source | Repo URL, commit SHA, extraction time (for re-sync) |

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS v4, `zod`, `react-markdown` |
| **Backend** | FastAPI, Python 3.12, Pydantic, `uv` |
| **Agent** | OpenAI Responses API with streamed tool calls, behind an `LLMClient` interface |
| **Highlighting** | Driver.js (MIT). No Shepherd.js or Intro.js (AGPL) |
| **Storage** | SQLite (local, tests) / Postgres on Neon (production), same code via `showroom.db.Connection` |
| **Hosting** | Vercel Services: static Vite build + FastAPI function, `/api/*` → backend |

---

## Quick Start

```bash
# Backend: API on http://localhost:8000, docs at /api/docs
cd backend
uv sync
uv run showroom serve --reload

# Frontend: UI on http://localhost:5173 (proxies /api/* to the backend)
cd frontend
npm install
npm run dev
```

The backend seeds the example prototypes from `prototypes/*` on startup. Without an OpenAI key the chat uses a
fallback agent without AI, so the UI works offline too.

### Environment Variables

See [backend/.env.example](backend/.env.example). All values are optional:

```env
# Postgres instead of local SQLite (set automatically on Vercel by the Neon integration)
DATABASE_URL=
# Required to register/sync/delete prototypes (X-Admin-Token header)
ADMIN_TOKEN=
# The AI agent and harvester
OPENAI_API_KEY=
AGENT=showroom.agent.chat:run_agent
HARVESTER=showroom.agent.harvest:harvest
# Rate limits
CHAT_PER_HOUR=60
SUBMISSIONS_PER_HOUR=5
```

---

## Connect Your Prototype

**Option A: just the URL.** Open the showroom, click "+ Add prototype", paste your GitHub URL. The harvester drafts the
manifest from your docs. Check `limits` and `steps`, then publish.

**Option B: your own manifest.**

1. Copy [template/showroom.yaml](template/showroom.yaml) to your repo root and fill it in.
2. Write a short `README.md` and `FAQ.md` in plain language. Mermaid diagrams in them are picked up.
3. Live mode: add `data-tour="<anchor-id>"` to key elements and include the bridge script.
   Captured mode: add screenshots and tag each one with its step.
4. Validate:

```bash
cd backend
uv run showroom validate ../path/to/your-prototype
```

Monorepos work too: point to a folder with `https://github.com/<owner>/<repo>/tree/<branch>/<folder>`.

---

## Project Structure

```text
AI-Hackathon/
├── backend/                      # FastAPI service (Python 3.12, uv)
│   ├── main.py                   # Vercel entrypoint
│   └── src/showroom/
│       ├── api/                  # Routes: prototypes, projects, demos, submissions, visitors, chat
│       ├── agent/                # Agent (Alex): chat, LLM client, harvester, memory, people search
│       ├── manifest/             # Pydantic schema, loader
│       ├── ingestion/            # GitHub tarball, docs, Mermaid, assets
│       ├── chat.py               # SSE streaming, CommandGuard, fallback agent
│       ├── harvest.py            # Harvester interface
│       ├── evals.py              # Eval runner
│       ├── db.py                 # SQLite / Postgres connection
│       ├── store.py              # Data access, context bundle
│       └── models.py             # API models incl. ContextBundle
├── frontend/                     # React + TypeScript (Vite)
│   └── src/
│       ├── space/                # Space view: planets, orbits, starfield
│       ├── shell/                # Layout
│       ├── demo/                 # LiveStage (iframe), CapturedStage (image + overlay), TourView
│       ├── chat/                 # Chat panel, streaming
│       ├── actions/              # Command types + guardCommand
│       ├── submit/               # Self-service submission dialog
│       └── diagrams/             # Mermaid rendering
├── prototypes/                   # Example prototypes
│   ├── invoice-ai/               # Live mode
│   └── meeting-notes/            # Captured mode
├── template/                     # showroom.yaml + evals.yaml templates
├── docs/
│   ├── CHALLENGE.md              # Original challenge text
│   └── PROJECT.md                # Spec, architecture, API contract
└── vercel.json                   # Vercel Services config
```

---

## API Endpoints

All routes live under `/api`. Interactive docs: [`/api/docs`](https://ai-hackathon-ashy-five.vercel.app/api/docs).
The full contract is in [PROJECT.md §8](docs/PROJECT.md#8-api-contract).

### Showroom

| Endpoint | Method | Description |
| --- | --- | --- |
| `/api/projects?topic=` | GET | Published prototypes as showroom cards |
| `/api/topics` | GET | All topics for filters |
| `/api/prototypes` | GET | Prototype list |
| `/api/prototypes/{id}` | GET | Validated manifest (also the allow-list for actions) |
| `/api/prototypes/{id}/context` | GET | Context bundle for the agent |
| `/api/prototypes/{id}/demos` | GET | Demo material (videos, slides, screenshots, links) |
| `/api/assets/{id}/{path}` | GET | Captured screenshots |
| `/api/chat` | POST | Chat turn, streamed as Server-Sent Events |

### Visitors and Events

| Endpoint | Method | Description |
| --- | --- | --- |
| `/api/visitors` | POST | Create a visitor after consent |
| `/api/visitors/{id}` | DELETE | "Delete my data" |
| `/api/visitors/{id}/memory` | GET/PUT | Visitor memory summary |
| `/api/events` | POST | Log a showroom event |

### Submissions

| Endpoint | Method | Auth | Description |
| --- | --- | --- | --- |
| `/api/submissions` | POST | Public, 5/h per IP | Submit a GitHub URL |
| `/api/submissions/{id}` | GET/PUT | `X-Edit-Token` | Read or edit the draft |
| `/api/submissions/{id}/publish` | POST | `X-Edit-Token` | Validate and publish |

### Admin

| Endpoint | Method | Auth | Description |
| --- | --- | --- | --- |
| `/api/prototypes` | POST | `X-Admin-Token` | Register a prototype from a GitHub URL |
| `/api/prototypes/{id}/sync` | POST | `X-Admin-Token` | Re-extract after new commits |
| `/api/prototypes/{id}` | DELETE | `X-Admin-Token` | Remove a prototype |
| `/api/health` | GET | – | Health check |

---

## Evals

Each prototype has an `evals.yaml` with test questions that mirror the jury criteria: expected limits, keywords,
actions, honest "I don't know" answers and phrases that must not appear.

```bash
cd backend
uv run showroom eval ../prototypes/invoice-ai -v
```

The checks are text matching, not an LLM judge, so read the answers with `-v` as well.

### Demo Script (acceptance test)

1. A new visitor opens the showroom, picks a prototype, gives consent; the agent starts the tour.
2. "Where do I see the costs?" → the agent highlights the right element.
3. "Does this work with our SAP data?" → the agent states the limit from the manifest.
4. A question not covered by the docs → the agent says it doesn't know and offers the team contact.
5. Switch to the prototype in the other demo mode → the tour works the same way.
6. Reload → the agent greets the returning visitor and refers to the SAP question.
7. "Delete my data" → after a reload the visitor is new again.

---

## Deployment

The repo is deployed as the Vercel project `ai-hackathon` with **Vercel Services** ([vercel.json](vercel.json)):

| Service | Root | Route |
| --- | --- | --- |
| `frontend` | `frontend/` | `/*` (static Vite build) |
| `backend` | `backend/` (`main:app`) | `/api/*` (FastAPI function) |

Every push to `main` deploys. In production `DATABASE_URL` points to Postgres (Neon); captured screenshots are
stored in the database, not on disk. Secrets (`OPENAI_API_KEY`, `ADMIN_TOKEN`, …) are set as Vercel environment
variables, never in the repo.

---

## Team

| Area | Owner | Folder |
| --- | --- | --- |
| Frontend | Sunny | `frontend/`, `bridge/` |
| Backend / data | Ben | `backend/src/showroom/` (except `agent/`) |
| Agent / OpenAI | Alex | `backend/src/showroom/agent/` |

Changes to the interfaces between areas (API shapes, context bundle, action format) are agreed by all three and
documented in [docs/PROJECT.md](docs/PROJECT.md). Agent and contributor rules: [CLAUDE.md](CLAUDE.md).

---

## Roadmap

### Minimum goal (challenge)

- [x] Showroom shell with agent panel
- [x] Manifest template in the repo + validator
- [x] Two prototypes the agent can demo: one live, one captured
- [x] Answers grounded in manifest + docs, limits stated openly
- [x] Streaming chat with guarded actions

### Stretch goals (challenge)

- [x] Concierge across several prototypes (topic filter, highlight, open project)
- [x] Recognition of returning visitors with consent and deletion
- [x] Self-service submissions with an AI harvester
- [ ] `showroom-bridge.js` with Driver.js for live highlighting (the shell already sends the commands)
- [ ] Handover to humans: `request_handover(summary)` sends the team a summary of the questions
- [ ] Personas (CTO vs. business unit)
- [ ] Analytics view per prototype based on events
- [ ] Voice

### Open questions

- Which LLMs may the teams use? (Default: OpenAI behind `LLMClient`.)
- Where does the showroom run long-term: community website or its own platform?
- Who maintains the manifest template and the showroom after the hackathon?
