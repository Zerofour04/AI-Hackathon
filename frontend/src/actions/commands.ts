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
  /** Agent tool show_step: go to a step of the running tour. */
  | { type: 'showStep'; stepId: string }
  /** Agent tool highlight_anchor: highlight an element of the running live demo. */
  | { type: 'highlightAnchor'; anchorId: string }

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
}

export const INITIAL_STATE: ShowroomState = {
  selectedId: null,
  highlightedIds: [],
  topicFilter: null,
  search: '',
  tour: null,
}

const findProject = (projects: Project[], id: string) =>
  projects.find((p) => p.manifest.id === id)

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
      return tourProject.manifest.steps.some((s) => s.id === cmd.stepId)
        ? cmd
        : reject(`unknown step "${cmd.stepId}"`)
    case 'highlightAnchor':
      if (!tourProject) return reject('no tour running')
      return tourProject.manifest.anchors.some((a) => a.id === cmd.anchorId)
        ? cmd
        : reject(`unknown anchor "${cmd.anchorId}"`)
    case 'closeDetail':
    case 'endTour':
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
      return { ...state, selectedId: cmd.id, tour: null }
    case 'closeDetail':
      return { ...state, selectedId: null }
    case 'startTour': {
      const steps = findProject(projects, cmd.id)?.manifest.steps ?? []
      const stepIndex = Math.max(0, steps.findIndex((s) => s.id === cmd.stepId))
      return {
        ...state,
        selectedId: cmd.id,
        tour: { projectId: cmd.id, stepIndex, anchorId: null },
      }
    }
    case 'endTour':
      return { ...state, tour: null }
    case 'showStep': {
      if (!state.tour) return state
      const steps = findProject(projects, state.tour.projectId)?.manifest.steps ?? []
      const stepIndex = steps.findIndex((s) => s.id === cmd.stepId)
      return stepIndex < 0 ? state : { ...state, tour: { ...state.tour, stepIndex, anchorId: null } }
    }
    case 'highlightAnchor':
      return state.tour ? { ...state, tour: { ...state.tour, anchorId: cmd.anchorId } } : state
  }
}
