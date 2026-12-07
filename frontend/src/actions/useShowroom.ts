import { useCallback, useEffect, useRef, useState } from 'react'
import { logEvent } from '../api/client'
import type { Project } from '../data/types'
import { applyCommand, guardCommand, INITIAL_STATE, type Command, type ShowroomState } from './commands'

export interface Showroom {
  state: ShowroomState
  /** Run commands from the agent or from UI clicks. Unknown ids are dropped. */
  run: (...commands: Command[]) => void
  setSearch: (query: string) => void
}

export function useShowroom(projects: Project[]): Showroom {
  const [state, setState] = useState<ShowroomState>(INITIAL_STATE)
  // Latest state for `run`, so several commands in a row see each other's effect.
  const stateRef = useRef(state)
  useEffect(() => {
    stateRef.current = state
  }, [state])

  const run = useCallback(
    (...commands: Command[]) => {
      let next = stateRef.current
      for (const raw of commands) {
        const cmd = guardCommand(raw, projects, next)
        if (!cmd) continue
        next = applyCommand(next, cmd, projects)
        trackEvent(cmd, next, projects)
      }
      stateRef.current = next
      setState(next)
    },
    [projects],
  )

  const setSearch = useCallback((search: string) => setState((s) => ({ ...s, search })), [])

  return { state, run, setSearch }
}

function trackEvent(cmd: Command, state: ShowroomState, projects: Project[]) {
  const tour = state.tour
  if (!tour) return
  const project = projects.find((p) => p.manifest.id === tour.projectId)
  if (!project || project.origin !== 'api') return
  const step = project.manifest.steps[tour.stepIndex]
  if (cmd.type === 'startTour') {
    logEvent({ prototype_id: tour.projectId, type: 'tour_started', step_id: step?.id })
  } else if (cmd.type === 'showStep') {
    logEvent({ prototype_id: tour.projectId, type: 'step_viewed', step_id: step?.id })
  }
}
