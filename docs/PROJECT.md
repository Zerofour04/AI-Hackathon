# AI Showroom Agent — Project Spec

> Hackathon challenge: build an agent that can demo any prototype that ships a showroom manifest, answer follow-up questions honestly, and recognise returning visitors.
> The original task is in [CHALLENGE.md](CHALLENGE.md) ([Google Doc](https://docs.google.com/document/d/1ZlHV3YVOawiB7jIwECmJ2A__BzDvr_KrQujWudFYFXc/edit?tab=t.0)).

## 1. Goal

Every hackathon prototype should be able to **explain itself** in the community's virtual showroom, without its team being present.

We build:

1. A **showroom shell** (React): demo on the left, agent chat on the right, prototype switcher on top.
2. A **showroom agent** (FastAPI + LLM with tool calling): reads a prototype's manifest and docs, walks visitors through the demo, answers questions, states limits openly.
3. A **shared contract** that any team can adopt in a few hours: `showroom.yaml` + optional `showroom-bridge.js` + `data-tour` anchors.

### Jury criteria (our definition of done)

- [ ] An outside visitor understands a prototype in **under 5 minutes** without the team.
- [ ] The agent answers **unplanned questions** correctly and **states limits honestly**.
- [ ] Connecting a new prototype takes **little effort** (manifest + one script tag, validated by a CLI).
- [ ] The agent **remembers the first visit** on the second one, and the memory **can be deleted** on request.

## 2. Scope

### MVP (must have)

- React shell with prototype switcher, demo pane and chat panel.
- `showroom.yaml` schema (Pydantic) + `validate` command.
- One agent with a small, fixed tool set (see §5).
- **Two prototypes**, one per demo mode:
  - **Live mode**: running app in an iframe, highlighting via `showroom-bridge.js` + Driver.js.
  - **Captured mode**: screenshots/slides tagged with step IDs, highlight regions drawn by the shell.
- Answers grounded in manifest + README + FAQ; "I don't know / this prototype can't do that" instead of guessing.
- **Returning-visitor memory** (cookie visitor ID + SQLite summary) with explicit consent and a "Delete my data" button.
- Simple event logging (`step_viewed`, `question_asked`, `tour_completed`, `drop_off`).
- Streaming chat responses.

### Stretch

- `request_handover(summary)`: visitor asks for a call, the team receives a summary of the questions.
- Concierge: "I have problem X" → recommend matching prototypes and switch to their tour.
- Personas (CTO vs. business unit) that change the depth and focus of explanations.
- Small analytics view per prototype based on events.
- Voice.

### Out of scope

Graph databases (e.g. Neo4j) for memory, multi-agent orchestration, autonomous browser control, real Teams/CRM integration, executing arbitrary code.

## 3. Architecture

```
┌──────────────────────────── React + TypeScript (Vite) ────────────────────────────┐
│  Prototype switcher                                                                │
│  ┌──────────────────────────────┐   ┌──────────────────────────────────────────┐  │
│  │ Demo pane                    │   │ Agent chat panel                         │  │
│  │  live:     <iframe> ◄─postMessage─ action executor (validates IDs)          │  │
│  │  captured: <img> + overlay   │   │  streaming messages, consent, delete     │  │
│  └──────────────────────────────┘   └──────────────────────────────────────────┘  │
└───────────────────────────────────────────┬────────────────────────────────────────┘
                                            │ HTTP / SSE
┌───────────────────────────────────────────▼────────────────────────────────────────┐
│ FastAPI backend                                                                     │
│  ├─ manifest loader + validator (Pydantic)                                          │
│  ├─ docs loader (README, FAQ per prototype)                                         │
│  ├─ agent runner (LLM + tool calling)                                               │
│  ├─ action guard (only IDs declared in the manifest pass)                           │
│  ├─ visitor memory (SQLite)                                                         │
│  └─ event log (SQLite)                                                              │
└───────────────────────────────────────────┬────────────────────────────────────────┘
                                            │
                                     LLM provider (behind an interface)
```

### Live prototype in an iframe: the bridge

The shell cannot touch DOM elements inside a cross-origin iframe. Every live prototype therefore includes:

```html
<script src="https://<showroom-host>/showroom-bridge.js" data-prototype="invoice-ai"></script>
```

The bridge:

- listens for `postMessage` commands from the shell: `highlight(anchor_id)`, `clear()`, `navigate(route)` (optional), `reset()` (optional);
- runs highlighting with **Driver.js (MIT)**. Do not use Shepherd.js or Intro.js (partly AGPL);
- reports back `ready`, `anchor_not_found` and visitor clicks on anchors (for events);
- checks `event.origin` against an allowed showroom origin.

### Captured prototype

The manifest maps each step to an image and optional highlight regions (relative coordinates, 0–1). The shell renders the image and draws an overlay. No code in the prototype is needed.

## 4. The contract: `showroom.yaml`

Lives in the **prototype's repo** (root). Example:

```yaml
schema_version: 1
id: invoice-ai
name: Invoice AI
status: prototype            # prototype | pilot (never "product")
one_liner: Extracts line items from PDF invoices and flags anomalies.
problem: Accounts payable teams spend hours typing invoice data by hand.
audience: [finance teams, controllers]
team:
  name: Team Ledger
  contact: ledger-team@example.org

demo:
  mode: live                 # live | captured
  url: https://invoice-ai.example.org/?demo=1
  reset_url: https://invoice-ai.example.org/api/demo/reset   # optional

anchors:                     # live mode: data-tour attributes in the app
  - id: upload-button
    description: Button to upload a PDF invoice
  - id: line-items-table
    description: Table of extracted line items
  - id: cost-summary
    description: Total costs and anomaly flags

steps:                       # 3 to 5 core demo steps
  - id: upload
    title: Upload an invoice
    explanation: The visitor uploads a sample PDF; no real data is used.
    anchor: upload-button
  - id: review
    title: Review extracted items
    explanation: Every line item is extracted with a confidence score.
    anchor: line-items-table
  - id: costs
    title: See costs and anomalies
    explanation: Unusual amounts compared to past invoices are flagged.
    anchor: cost-summary

limits:                      # what the prototype CANNOT do
  - Only German and English invoices.
  - No ERP integration (SAP, DATEV) yet; export is CSV only.
  - Handwritten invoices are not supported.

docs:                        # plain-language docs, relative to repo root
  readme: README.md
  faq: FAQ.md
```

Captured mode replaces `demo.url` and `anchors` with images per step:

```yaml
demo:
  mode: captured
steps:
  - id: upload
    title: Upload an invoice
    explanation: ...
    image: captures/01-upload.png
    regions:
      - { x: 0.62, y: 0.10, w: 0.20, h: 0.08, label: Upload button }
```

**Validation:** `python -m showroom validate path/to/showroom.yaml` checks the schema, that step anchors exist in `anchors`, that images and docs exist, and that there are 3–5 steps and at least one limit.

## 5. Agent

### Context per turn

- System prompt (fixed, the same in every turn): role, honesty rules, tool usage rules, answer in the visitor's language (German or English) in 2–5 sentences, persona (stretch).
- Context message: a user-role message before the chat, marked as data from the showroom, not instructions. It holds one labeled JSON value per line, within one budget of 30,000 characters, most important first:
  - Manifest of the open prototype (compact form, with the card fields and the limits).
  - Current demo state: only `current_step`, and only if it is a step of the open prototype.
  - Its Mermaid diagrams as a numbered list of titles (the index for `show_diagram`; at most 10 titles of at most 80 characters).
  - Visitor memory (only with consent): the latest remembered turns.
  - Catalog of all published prototypes (`id`, `name`, `one_liner`, `topic`): the allow-list for navigation.
  - README + FAQ of the open prototype, cut to the budget that is left (no RAG needed for the MVP).

### Tools

| Tool | Purpose | Guard |
|---|---|---|
| `filter_topic(topic \| null)` | Zoom the space view to one topic; `null` shows all (`filter`) | topic exists in the catalog |
| `open_project(project_id)` | Zoom to a prototype and open its detail panel (`openDetail`) | id exists in the catalog |
| `highlight_projects(project_ids)` | Light up matching prototypes; an empty list ends the highlight (`highlight`) | every id exists in the catalog |
| `start_tour(project_id, step_id?)` | Start the guided tour, optionally at a step (`startTour`) | id in the catalog; `step_id` only for the open prototype and in its manifest |
| `show_step(step_id)` | Go to a demo step (live: highlight its anchor; captured: show its image + regions) (`showStep`) | a prototype is open and its tour runs; `step_id` must exist in its manifest |
| `highlight_anchor(anchor_id)` | Highlight a specific element outside the step flow ("Where do I see the costs?") (`highlightAnchor`) | a prototype is open in live mode and its tour runs; `anchor_id` must exist in its manifest |
| `show_diagram(diagram_index)` | Open a Mermaid diagram of the open prototype full screen, e.g. the architecture for "How does it work?" (`showDiagram` with the prototype's `id`) | a prototype is open, also one that `open_project` or `start_tour` opened in the same turn (the agent then reads its context bundle, and that call returns its diagram list); the index exists in its diagram list |
| `close_detail()`, `end_tour()`, `close_diagram()` | Close the detail panel, end the tour, close the diagram (`closeDetail`, `endTour`, `closeDiagram`) | none |
| `get_prototype_info()` | Structured manifest data (limits, team, status, steps, anchors) | read-only; a prototype is open |
| `request_handover(summary)` *(stretch)* | Visitor wants a call with the team | requires visitor confirmation in the UI |
| `recommend_prototypes(need)` *(stretch)* | Concierge across all prototypes | read-only |

The tools map to the frontend's commands (`showStep`, `highlightAnchor`, and for the space view
`filter`, `highlight`, `openDetail`, `startTour`, …; see §8 Chat). The backend streams them as
`event: action` and drops every command with unknown ids; the **frontend executes only commands
whose IDs are declared** (`guardCommand`), as a second check. The agent checks each tool call
first: a call with an unknown id sends nothing, is logged, and returns an error to the model so
that it can correct itself. A tour runs if `demo_state.current_step` names a step of the open
prototype, or after `start_tour` in the same turn. A turn has at most 4 tool rounds and 60 s;
each model request has a 30 s timeout, 1 retry and at most 8,000 output tokens.

### Honesty rules (system prompt)

- Answer only from manifest, README, FAQ and memory. If the answer is not there, say so explicitly ("X is not covered in the documentation") and offer a handover to the team.
- When a question touches a listed limit, state the limit explicitly. Use the words of the manifest and the docs for limits and facts (e.g. "not supported", "deleted").
- In a negative answer, do not repeat the asked-about claim as a sentence.
- Never describe the prototype as a finished product.

### LLM provider

The tool-calling agent sits behind a small `LLMClient` interface (`backend/src/showroom/agent/llm.py`) so the provider can be swapped. Default: the OpenAI Responses API with streamed tool calls; model from `OPENAI_CHAT_MODEL` (default `gpt-6.2-sol`), key from `OPENAI_API_KEY` in the environment, else in `backend/.env`. `POST /api/chat` uses this agent with `AGENT=showroom.agent.chat:run_agent` (§8); its optional keyword `llm` takes another `LLMClient`, e.g. a fake in tests. **Open question:** which LLMs are allowed at the hackathon.

## 6. Visitor memory

- Anonymous **visitor ID** in a first-party cookie. Created only after the visitor gives consent in the chat panel.
- SQLite tables: `visitors(id, created_at, consent)`, `visits(id, visitor_id, prototype_id, started_at)`, `memory(visitor_id, summary, updated_at)`.
- At the end of a visit (or every N messages) the agent writes a short summary: prototypes seen, questions asked, open interests.
- On a return visit the summary goes into the context: "Welcome back, last time you asked about SAP integration…"
- **"Delete my data"** button → `DELETE /visitors/{id}` removes all rows and the cookie. The agent also handles "forget me" in chat.
- No names or emails unless the visitor enters them for a handover.

## 7. Events

`POST /events` with `{ visitor_id?, prototype_id, type, step_id?, payload?, ts }`.
Types: `tour_started`, `step_viewed`, `question_asked`, `limit_stated`, `tour_completed`, `drop_off`, `handover_requested`.

## 8. API contract

All routes live under `/api`. Interactive docs with examples: `/api/docs` (production: https://ai-hackathon-ashy-five.vercel.app/api/docs).
Changes to this section must be agreed by all three owners (see `CLAUDE.md`).

### Frontend (Sunny)

| Method | Path | Description |
|---|---|---|
| GET | `/api/prototypes` | List prototypes for the switcher (`id`, `name`, `one_liner`, `mode`, `team`) |
| GET | `/api/prototypes/{id}` | Validated manifest: steps, anchors, demo mode, live URL. Also the allow-list for actions |
| GET | `/api/assets/{id}/{image}` | Captured screenshots (`image` as in `steps[].image`) |
| POST | `/api/visitors` | `{ "consent": true }` → `{ id, created_at }`; store `id` client-side |
| DELETE | `/api/visitors/{id}` | "Delete my data": removes visitor, memory and events |
| POST | `/api/events` | `{ prototype_id, type, visitor_id?, step_id?, payload? }` |
| POST | `/api/chat` | Chat turn, streamed (see below). **Not built yet** |

### Self-service submissions (frontend: Sunny, harvester: Alex)

Anyone can add a prototype with just its GitHub URL. A harvester fetches the repository and fills
a draft dataset (the content of a `showroom.yaml`) with AI. The submitting team reviews and edits
the draft, then publishes it. Drafts are not visible in the showroom until published.

**Auto-publish** (`AUTO_PUBLISH`, default on): if the AI draft has no problems, `POST
/api/submissions` publishes it at once and answers with status `published` and `prototype_id`.
A draft with problems, or whose id another prototype already uses, stays a draft. The team can
still edit and re-publish with the `edit_token`. Set `AUTO_PUBLISH=false` to review every draft
first.

| Method | Path | Description |
|---|---|---|
| POST | `/api/submissions` | `{ "github_url": ... }`, public, max. 5 per IP and hour. Returns the draft plus `edit_token` (shown only once; keep it, e.g. in localStorage) |
| GET | `/api/submissions/{id}` | Draft (`manifest`), `problems` that block publishing, `documents`, `diagrams`, `assets`. Header `X-Edit-Token` |
| PUT | `/api/submissions/{id}` | `{ "manifest": {...} }` replaces the draft with the team's edits; returns updated `problems` |
| POST | `/api/submissions/{id}/publish` | Validates and publishes; afterwards the prototype is in `/api/prototypes`. 422 with `problems` if invalid, 409 if the id is taken |

Status: `draft` → `published`, or `failed` with an `error` message if the harvest failed.
Every AI-filled field is a suggestion: the UI should ask the team to check at least `limits` and `steps`.

**Harvester interface (Alex)** — `backend/src/showroom/harvest.py`:

```python
def harvest(github_url: str) -> HarvestResult  # raise HarvestError("message for the team") on failure

class HarvestResult(BaseModel):
    manifest: dict             # draft showroom.yaml content; may be incomplete
    documents: list[Document]  # README, FAQ, docs (kind: readme | faq | doc)
    diagrams: list[Diagram]    # Mermaid diagrams
    assets: list[AssetFile]    # images referenced by steps[].image (path, media_type, content)
    commit_sha: str | None
```

Plug it in with the env var `HARVESTER=showroom.agent.harvest:harvest` (module:function).
Until then `basic_harvest` is used, which only works for repos that already contain a `showroom.yaml`.

The AI harvester `showroom.agent.harvest:harvest` fetches the repository anonymously (never with
`GITHUB_TOKEN`) and keeps a valid `showroom.yaml` as it is, without AI. Else one structured model
call drafts a captured-mode dataset from the README, FAQ and other Markdown docs (60,000
characters in total), their Mermaid diagrams and up to 5 images that the docs show (png, jpg,
webp, gif; max. 4 MB each; files inside the repository only). If the draft has problems, they go
back to the model once. The draft holds only facts from the docs: the one-liner, problem, goal,
size and each audience, limit, challenge and learning come with an exact quote of the docs, and
code keeps a text only if its quote is in the docs and holds every name and number of the text.
Names and numbers in steps, contacts and links must be in the docs too. A text without evidence
becomes "Not documented yet" or goes. This shows where a text comes from, not that it is true: a
claim that the README itself makes passes. Without an image in the docs, the steps show a bundled
placeholder; without a preview, the draft gets the procedural planet (`preview.gif`). A
`showroom.yaml` over 64 KB, not in UTF-8 or with YAML aliases is not parsed. The manifest,
documents and diagrams together stay within 3 MB of JSON (the README stays, other items are left
out). Before the contacts and links that the docs name, it adds the top 5 GitHub
contributors (no bots) with only what they published on GitHub (display name, profile, a LinkedIn
account linked on the profile; never emails), for the team to check before it publishes.

Opt-in LinkedIn suggestions (`HARVEST_PEOPLE_SEARCH=1`; off by default, also in production;
`backend/src/showroom/agent/people.py`): for each of these authors whose GitHub profile links no
LinkedIn account, the harvester asks the OpenAI `web_search` tool (cached index only; no
linkedin.com page is fetched) for their LinkedIn profile. Only `linkedin.com/in/…` URLs that the
search cites count. A profile is suggested only if its name matches the GitHub name and at least
two other signals agree with GitHub (company, location, GitHub login or website, the repository
or hackathon), confirmed by one more search. If several profiles pass, a pairwise judge and a
Bradley-Terry fit must give the top one a win probability of at least 0.75 against the second.
Any doubt or error gives no suggestion, and the harvest never fails because of it. A suggestion
comes last in `links`, labelled "<name> (LinkedIn, unconfirmed)" (`UNCONFIRMED_LINKEDIN` in
`backend/src/showroom/harvest.py`). Publishing, also auto-publish, leaves out every link with
this marker: the prototype goes live without the guess, and the draft keeps it. The submit
result and the private link (`/#submission=<id>&token=<edit_token>`) show each suggestion with
two buttons: "Yes, add it" changes the label to "<name> (LinkedIn)", "Remove" deletes the link.
Each saves the draft (`PUT /api/submissions/{id}`) and publishes again; a draft that cannot be
published keeps the change. Max. 6 web searches per person and 25 s for all of them; emails and
phone numbers never go into a request, and the log holds only counts and fixed codes. Check one
GitHub user by hand (needs the OpenAI key, not the flag):
`uv run python -m showroom.agent.people <login> [--repo owner/name]`. Settings:

| Env var | Default | Description |
|---|---|---|
| `OPENAI_API_KEY` | – | Needed for repositories without a valid `showroom.yaml` |
| `OPENAI_HARVEST_MODEL` | `gpt-6-luna` | Model of the draft call. One deadline, 100 s from the start of the download: each call gets at most 45 s and none starts after it |
| `HARVEST_PEOPLE_SEARCH` | off | `1` turns on the LinkedIn suggestions above (at most 25 s more per harvest) |
| `OPENAI_PEOPLE_MODEL` | `gpt-6-luna` | Model of the LinkedIn suggestions; it must support the `web_search` tool |

### Projects (showroom cards)

| Method | Path | Description |
|---|---|---|
| GET | `/api/projects?topic=` | All published projects as cards, optionally filtered by topic |
| GET | `/api/projects/{id}` | One project |
| GET | `/api/topics` | All topics, e.g. for filter buttons |

```json
{
  "id": "invoice-ai",
  "title": "Invoice AI",
  "topic": "Finance",
  "size": "3 people",
  "goal": "Reads line items from PDF invoices ...",
  "challenges": ["..."],
  "learnings": ["..."],
  "links": [{ "label": "GitHub", "url": "https://..." }],
  "contacts": [{ "name": "Team Ledger", "role": "Team", "email": "ledger-team@example.org" }],
  "preview_url": "/api/assets/invoice-ai/assets/preview.gif"
}
```

The fields come from the manifest (`topic`, `size`, `goal`, `challenges`, `learnings`, `links`,
`contacts`, all optional; `title` = `name`; `goal` falls back to `one_liner`; `contacts` falls back
to `team`). The harvester fills them, the team reviews them before publishing.
`preview_url` is set when the manifest has `preview: <image path in the repo>`, e.g. an animated
GIF that the harvester adds; it is stored and served like the step images (else `null`).

### Demo material

Every prototype can have any number of demo items besides its tour steps: videos, slides,
screenshots, the live app or other links. Kinds: `live`, `video`, `slides`, `screenshot`, `link`.
Optionally an item belongs to a tour step (`step_id`). Demos stay when a prototype is re-published.

| Method | Path | Description |
|---|---|---|
| GET | `/api/prototypes/{id}/demos` | All demo items in display order (public) |
| POST | `/api/prototypes/{id}/demos` | Add a link: `{ kind, title, url (https), description?, step_id? }` |
| POST | `/api/prototypes/{id}/demos/upload` | Upload a file (multipart: `file`, `kind`, `title`, `description?`, `step_id?`). Screenshots png/jpg/webp/gif, videos mp4/webm, slides pdf/pptx; max. 4 MB, larger videos as a link |
| DELETE | `/api/prototypes/{id}/demos/{demo_id}` | Remove an item |
| GET | `/api/demos/{demo_id}/file` | Uploaded file (`file_url` of an item) |

Adding and deleting requires `X-Admin-Token`, or the `X-Edit-Token` of the submission that
published the prototype. The context bundle for the agent includes `demos`.

### Agent (Alex)

The agent lives inside the backend (`backend/src/showroom/agent/`) and uses Python functions directly;
the HTTP endpoints are for inspecting the same data.

| Python | HTTP | Description |
|---|---|---|
| `store.get_context(conn, id)` → `ContextBundle` | `GET /api/prototypes/{id}/context` | Manifest, documents, Mermaid diagrams, source |
| `store.get_memory(conn, visitor_id)` | `GET /api/visitors/{id}/memory` | Visitor memory summary |
| `store.set_memory(conn, visitor_id, summary)` | `PUT /api/visitors/{id}/memory` | Replace the summary |
| `store.list_prototypes(conn)` | `GET /api/prototypes` | For the concierge (stretch) |

### Admin (not public; requires `X-Admin-Token`)

| Method | Path | Description |
|---|---|---|
| POST | `/api/prototypes` | Register from `{ "github_url": ... }` |
| POST | `/api/prototypes/{id}/sync` | Re-extract if the repo has new commits |
| DELETE | `/api/prototypes/{id}` | Remove a prototype |
| GET | `/api/health` | Health check (no token) |

### Chat: `POST /api/chat`

Request (`prototype_id` is the open project, or left out / `null` when the visitor is in the space
view and has not opened one):

```json
{
  "prototype_id": "invoice-ai",
  "visitor_id": "…or null",
  "messages": [{ "role": "user", "content": "Does this work with SAP?" }],
  "demo_state": { "current_step": "review" }
}
```

Response: Server-Sent Events. Actions are the frontend's command objects
(`frontend/src/actions/commands.ts`), sent unchanged:

```
event: text    data: {"delta": "Not yet – "}
event: action  data: {"type": "startTour", "id": "invoice-ai", "stepId": "costs"}
event: action  data: {"type": "highlightAnchor", "id": "invoice-ai", "anchorId": "cost-summary"}
event: done    data: {}
event: error   data: {"message": "..."}
```

| Command | Fields | Checked against |
|---|---|---|
| `highlight` | `ids: string[]` (empty clears) | project ids |
| `filter` | `topic: string \| null` | topics of the projects (case-insensitive, sent in stored spelling) |
| `openDetail` | `id` | project ids |
| `closeDetail` | – | – |
| `startTour` | `id`, `stepId?` | project id; step of that project |
| `endTour` | – | – |
| `showStep` | `id?`, `stepId` | steps of that project (default: active project) |
| `highlightAnchor` | `id?`, `anchorId` | anchors of that project (default: active project) |
| `showDiagram` | `id?`, `index` | diagrams of that project (default: active project) |
| `closeDiagram` | – | – |

The active project is `prototype_id`, and changes when the agent sends `openDetail` or
`startTour`. Commands with unknown types, extra fields or unknown ids are dropped and logged.

The agent names the project in `showStep` and `highlightAnchor` (`id`), because its reply can
arrive after the visitor moved on to another project's tour: the frontend drops such a command
unless the tour of that project runs. Without `id` (UI clicks, the fallback agent), the frontend
applies them to the running tour.

Split of work:

- **Ben**: route, SSE streaming, loading catalog, bundle and memory, dropping commands with unknown
  ids (`showroom/chat.py: CommandGuard`), rate limits.
- **Alex**: the agent (see below); plus updating the memory summary.
- **Sunny**: reads the stream, renders text, runs each `action` through `guardCommand` and applies it.

The agent is an async generator, chosen with the `AGENT` env var (`<module>:<function>`, like
`HARVESTER`):

```python
async def run_agent(messages, catalog, bundle, demo_state, memory):
    yield TextDelta("Here are the finance projects. ")
    yield {"type": "filter", "topic": "Finance"}
```

- `messages: list[ChatMessage]`, oldest first.
- `catalog: list[CatalogEntry]`: every published project (`id`, `name`, `one_liner`, `topic`).
- `bundle: ContextBundle | None`: the open project, `None` in the space view.
- `demo_state: dict`, `memory: Memory | None` (only with a visitor and consent).

It yields `TextDelta(delta)` and commands as dicts or the `Command` models in `showroom/chat.py`.
Until Alex sets `AGENT`, `showroom.chat:fallback_agent` answers without AI: in the space view it
filters by a named topic or opens a named project; in a project it walks the tour and lists the
limits. Chat requests are limited per IP (`CHAT_PER_HOUR`, default 60) and in total
(`CHAT_PER_HOUR_TOTAL`).


## 9. Repository layout

```
/
├─ CLAUDE.md
├─ docs/
│  ├─ PROJECT.md              # this file
│  └─ ONBOARDING.md           # "connect your prototype in 30 minutes"
├─ backend/                   # FastAPI (Python 3.12, uv)
│  └─ showroom/
│     ├─ api/                 # routes
│     ├─ agent/               # runner, tools, prompts, LLMClient
│     ├─ manifest/            # Pydantic schema, loader, validator CLI
│     ├─ memory/              # visitor memory
│     └─ events/
├─ frontend/                  # React + TypeScript (Vite)
│  └─ src/
│     ├─ shell/               # layout, prototype switcher
│     ├─ demo/                # live (iframe) + captured views
│     ├─ chat/                # chat panel, consent, delete
│     └─ actions/             # action executor + guard
├─ bridge/                    # showroom-bridge.js (+ Driver.js)
├─ template/                  # showroom.yaml template, README/FAQ templates
└─ prototypes/                # registered prototypes (manifests, captures, docs)
   ├─ <live-prototype>/
   └─ <captured-prototype>/
```

## 10. Milestones

1. **Contract**: manifest schema, validator, template, two example manifests.
2. **Vertical slice (captured)**: shell + chat + agent + `show_step` on the captured prototype, end to end.
3. **Honest answers**: README/FAQ grounding, limit handling, test questions (see §11).
4. **Live mode**: bridge + Driver.js + `highlight_anchor` on the live prototype.
5. **Memory**: consent, visitor ID, summary, delete.
6. **Events + polish**: events, streaming, onboarding doc.
7. **Stretch**: handover, concierge, personas.

## 11. Demo script / acceptance test

1. A new visitor opens the showroom, picks prototype A, gives consent, and the agent starts the tour.
2. The visitor asks "Where do I see the costs?" and the agent highlights the right element.
3. The visitor asks "Does this work with our SAP data?" and the agent states the limit from the manifest; it does not guess.
4. The visitor asks something not covered by the docs; the agent says it doesn't know and offers a team contact.
5. The visitor switches to prototype B (other demo mode) and the tour works the same way.
6. Reload or a new session: the agent greets the returning visitor and refers to the SAP question.
7. The visitor clicks "Delete my data", reloads, and the agent treats them as a new visitor.

A set of **eval questions** per prototype lives next to each manifest in `evals.yaml` and is run
before the demo: `uv run showroom eval ../prototypes/<name>` in `backend/` (option `--agent
module:function`, default the `AGENT` setting; `-v` prints every answer). Each case can expect a
limit from the manifest (`expect_limit`), keywords (`keywords`, give them in English and German),
an action (`expect_action`), an honest "I don't know" (`expect_unknown`) and phrases that must not
appear (`must_not_say`). Format and examples: `template/evals.yaml`, `prototypes/*/evals.yaml`.

The checks are text matching, not an LLM judge. An answer that lists every limit passes every
limit question, so read the answers with `-v` too; an LLM judge can be added later.

## 12. Open questions

- Which LLMs may teams use? (Current default: OpenAI behind `LLMClient`.)
- Where does the showroom run: community website or our own platform? (Affects the bridge origin allow-list and cookies.)
- Which two real hackathon prototypes do we connect, or do we build two small sample prototypes ourselves?
- Who maintains the manifest template and the showroom after the hackathon?
- Team split (frontend / backend-agent / UX) and owners per milestone.
