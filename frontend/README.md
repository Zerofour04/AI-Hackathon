# Showroom frontend

React + TypeScript (Vite), Tailwind CSS v4. Owner: Sunny. Spec: `docs/PROJECT.md`.

```bash
npm install
npm run dev     # http://localhost:5173, /api is proxied to FastAPI on :8000
npm run build   # type check + production build
npm run lint
```

Without a running backend, the showroom shows the local sample projects only
("Offline: sample data" in the header).

Layout test with many projects (dev server only): `http://localhost:5173/?stress=100`
adds 100 generated projects, 80% of them in the topic "AI".

## Structure (`src/`)

| Folder | Content |
|---|---|
| `api/` | zod schemas mirroring the backend models, fetch helpers, event logging |
| `data/` | `useProjects` (backend prototypes + sample projects), frontend-only metadata (topic, size, challenges, learnings, links, contacts), `learningTags.ts`: fixed buzzword list with aliases |
| `submit/` | "Add prototype" dialog: GitHub link check and duplicate detection (submitting is simulated for now) |
| `actions/` | `Command` type, `guardCommand` (drops unknown ids), `applyCommand`, `useShowroom` |
| `space/` | SpaceView: one sun per topic, projects as orbiting planets, starfield |
| `shell/` | Layout, header (search, topic chips), detail panel |
| `demo/` | TourView: captured screenshots with regions, live iframe |
| `diagrams/` | `MermaidDiagram` (Mermaid text → SVG, lazy-loaded), `DiagramViewer` (full screen, zoom, pan, source) |
| `chat/` | Chat panel and `sendMessage(text, context) -> { text, commands }` (keyword fake for now) |

## Commands

Agent replies and UI clicks use the same handler: `run(...commands)`.

| Command | Effect |
|---|---|
| `highlight(ids)` | Planets light up, the rest is dimmed |
| `filter(topic)` | Only projects of this topic are shown (`null`: all) |
| `openDetail(id)` / `closeDetail` | Zoom to the planet and open the detail panel |
| `startTour(id, stepId?)` / `endTour` | Open the tour of a project |
| `showStep(stepId)` | Agent tool `show_step` |
| `highlightAnchor(anchorId)` | Agent tool `highlight_anchor` (live demo, via the bridge) |
| `showDiagram(index, id?)` / `closeDiagram` | Open a Mermaid diagram full screen; proposed agent tool `show_diagram` |

Agent actions from the backend (`show_step`, `highlight_anchor`, `show_diagram`,
`recommend_prototypes`) are converted to commands in `actions/agentActions.ts`.

Every command passes `guardCommand` first: ids that are not in the loaded data or the
project's manifest are dropped and logged.

## Next steps (UI)

Ideas, not built yet:

- **Event galaxies:** a new view above the SpaceView shows each event (hackathon) as
  its own galaxy. Arrow buttons (and the arrow keys) switch between galaxies; picking
  one zooms into its suns and planets. Needs an event id on prototypes from the backend.
- **News satellite:** a small satellite orbits the scene and announces new events and
  newly published prototypes in a short speech bubble. Clicking it opens the event or
  the project.
- **Smooth transitions:** animated zoom from galaxy to topic sun to planet, so visitors
  keep their bearings.
