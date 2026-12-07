/**
 * One command handler for agent actions and UI clicks.
 *
 * Every command goes through `guardCommand` first: commands that reference ids
 * not declared in the data (projects, topics, manifest steps and anchors) are
 * dropped and logged. Never bypass this guard (see CLAUDE.md).
 */
import type { Project } from '../data/types'

export type Command =
  /** Light up these planets, dim the rest. Empty list clears the highlight. */
  | { type: 'highlight'; ids: string[] }
  /** Show only planets of this topic; null shows all. */
  | { type: 'filter'; topic: string | null }
  /** Zoom to the planet and open its detail panel. */
  | { type: 'openDetail'; id: string }
  | { type: 'closeDetail' }
  /** Open the tour view of a project, optionally at a step. */
  | { type: 'startTour'; id: string; stepId?: string }
  | { type: 'endTour' }
  /**
   * Agent tool show_step: go to a step of the running tour. The agent names the tour's project
   * in `id`, because its reply can arrive after the visitor moved on to another project's tour.
   */
  | { type: 'showStep'; id?: string; stepId: string }
  /**
   * Agent tool highlight_anchor: highlight an element of the running live demo. `id` as in
   * showStep.
   */
  | { type: 'highlightAnchor'; id?: string; anchorId: string }
  /**
   * Agent tool show_diagram (proposed): open a Mermaid diagram of a project full screen.
   * `index` is the position in the project's diagram list (context bundle order).
   * Without `id`: the project of the running tour, else the selected project.
   */
  | { type: 'showDiagram'; id?: string; index: number }
  | { type: 'closeDiagram' }

export interface TourState {
  projectId: string
  stepIndex: number
  anchorId: string | null
}

export interface ShowroomState {
  selectedId: string | null
  highlightedIds: string[]
  topicFilter: string | null
  search: string
  tour: TourState | null
  /** Open diagram viewer. */
  diagram: { projectId: string; index: number } | null
}

export const INITIAL_STATE: ShowroomState = {
  selectedId: null,
  highlightedIds: [],
  topicFilter: null,
  search: '',
  tour: null,
  diagram: null,
}

const findProject = (projects: Project[], id: string) =>
  projects.find((p) => p.manifest.id === id)

/** The project a command without explicit id refers to: running tour first, then the selection. */
const currentProjectId = (state: ShowroomState) => state.tour?.projectId ?? state.selectedId

/** Returns the command if every id in it is known, otherwise null. */
export function guardCommand(
  cmd: Command,
  projects: Project[],
  state: ShowroomState,
): Command | null {
  const reject = (reason: string) => {
    console.warn(`Dropped command ${cmd.type}: ${reason}`, cmd)
    return null
  }
  const tourProject = state.tour ? findProject(projects, state.tour.projectId) : undefined

  switch (cmd.type) {
    case 'highlight': {
      const ids = cmd.ids.filter((id) => findProject(projects, id))
      if (cmd.ids.length > 0 && ids.length === 0) return reject('no known project ids')
      return { ...cmd, ids }
    }
    case 'filter':
      if (cmd.topic !== null && !projects.some((p) => p.meta.topic === cmd.topic)) {
        return reject(`unknown topic "${cmd.topic}"`)
      }
      return cmd
    case 'openDetail':
      return findProject(projects, cmd.id) ? cmd : reject(`unknown project "${cmd.id}"`)
    case 'startTour': {
      const project = findProject(projects, cmd.id)
      if (!project) return reject(`unknown project "${cmd.id}"`)
      if (cmd.stepId && !project.manifest.steps.some((s) => s.id === cmd.stepId)) {
        return reject(`unknown step "${cmd.stepId}"`)
      }
      return cmd
    }
    case 'showStep':
      if (!tourProject) return reject('no tour running')
      if (cmd.id !== undefined && cmd.id !== tourProject.manifest.id) {
        return reject(`the tour of "${cmd.id}" is not running`)
      }
      return tourProject.manifest.steps.some((s) => s.id === cmd.stepId)
        ? cmd
        : reject(`unknown step "${cmd.stepId}"`)
    case 'highlightAnchor':
      if (!tourProject) return reject('no tour running')
      if (cmd.id !== undefined && cmd.id !== tourProject.manifest.id) {
        return reject(`the tour of "${cmd.id}" is not running`)
      }
      return tourProject.manifest.anchors.some((a) => a.id === cmd.anchorId)
        ? cmd
        : reject(`unknown anchor "${cmd.anchorId}"`)
    case 'showDiagram': {
      const id = cmd.id ?? currentProjectId(state)
      const project = id ? findProject(projects, id) : undefined
      if (!project) return reject(id ? `unknown project "${id}"` : 'no project open')
      if (!Number.isInteger(cmd.index) || !project.diagrams[cmd.index]) {
        return reject(`project "${id}" has no diagram ${cmd.index}`)
      }
      return { ...cmd, id: project.manifest.id }
    }
    case 'closeDetail':
    case 'endTour':
    case 'closeDiagram':
      return cmd
  }
}

/** Pure state transition for an already guarded command. */
export function applyCommand(
  state: ShowroomState,
  cmd: Command,
  projects: Project[],
): ShowroomState {
  switch (cmd.type) {
    // Filter and highlight close the detail view if the selected project drops out of focus.
    case 'highlight': {
      const keep = cmd.ids.length === 0 || (state.selectedId !== null && cmd.ids.includes(state.selectedId))
      return { ...state, highlightedIds: cmd.ids, selectedId: keep ? state.selectedId : null }
    }
    case 'filter': {
      const selectedTopic = findProject(projects, state.selectedId ?? '')?.meta.topic
      const keep = cmd.topic === null || selectedTopic === cmd.topic
      return { ...state, topicFilter: cmd.topic, selectedId: keep ? state.selectedId : null }
    }
    case 'openDetail':
      return { ...state, selectedId: cmd.id, tour: null, diagram: null }
    case 'closeDetail':
      return { ...state, selectedId: null, diagram: null }
    case 'startTour': {
      const steps = findProject(projects, cmd.id)?.manifest.steps ?? []
      const stepIndex = Math.max(0, steps.findIndex((s) => s.id === cmd.stepId))
      return {
        ...state,
        selectedId: cmd.id,
        tour: { projectId: cmd.id, stepIndex, anchorId: null },
        diagram: null,
      }
    }
    case 'endTour':
      return { ...state, tour: null, diagram: null }
    case 'showStep': {
      if (!state.tour) return state
      const steps = findProject(projects, state.tour.projectId)?.manifest.steps ?? []
      const stepIndex = steps.findIndex((s) => s.id === cmd.stepId)
      return stepIndex < 0 ? state : { ...state, tour: { ...state.tour, stepIndex, anchorId: null } }
    }
    case 'highlightAnchor':
      return state.tour ? { ...state, tour: { ...state.tour, anchorId: cmd.anchorId } } : state
    case 'showDiagram': {
      // The guard has filled in the id. Outside a tour, also select the project,
      // so its details are open behind the viewer.
      const projectId = cmd.id ?? currentProjectId(state)
      if (!projectId) return state
      return {
        ...state,
        selectedId: state.tour ? state.selectedId : projectId,
        diagram: { projectId, index: cmd.index },
      }
    }
    case 'closeDiagram':
      return { ...state, diagram: null }
  }
}
