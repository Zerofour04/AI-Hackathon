/**
 * Showroom shell: header with search and topic filter, the space view (or the
 * tour of one project) in the middle, the guide chat on the right.
 * See docs/PROJECT.md §3.
 */
import { useState } from 'react'
import { useShowroom } from '../actions/useShowroom'
import { ChatPanel } from '../chat/ChatPanel'
import { TourView } from '../demo/TourView'
import { useProjects } from '../data/useProjects'
import { SpaceView } from '../space/SpaceView'
import { DetailPanel } from './DetailPanel'
import { Header } from './Header'

export function ShowroomShell() {
  const { projects, topics, topicColor, loading, backendOnline } = useProjects()
  const { state, run, setSearch } = useShowroom(projects)
  const [chatCollapsed, setChatCollapsed] = useState(false)

  const byId = (id: string | null) => projects.find((p) => p.manifest.id === id)
  const selected = byId(state.selectedId)
  const tourProject = state.tour ? byId(state.tour.projectId) : undefined

  return (
    <div className="flex h-screen flex-col overflow-hidden">
      <Header topics={topics} state={state} run={run} setSearch={setSearch} backendOnline={backendOnline} />

      <main className="flex min-h-0 flex-1">
        <section className="relative min-w-0 flex-1">
          {state.tour && tourProject ? (
            <TourView project={tourProject} tour={state.tour} color={topicColor(tourProject.meta.topic)} run={run} />
          ) : (
            <>
              <SpaceView projects={projects} topics={topics} state={state} run={run} />
              {selected && <DetailPanel project={selected} color={topicColor(selected.meta.topic)} run={run} />}
              {loading && (
                <div className="absolute bottom-4 left-4 rounded-full bg-white/5 px-3 py-1 text-xs text-slate-400">
                  Loading prototypes…
                </div>
              )}
            </>
          )}
        </section>

        <ChatPanel
          projects={projects}
          state={state}
          run={run}
          collapsed={chatCollapsed}
          onToggle={() => setChatCollapsed((c) => !c)}
        />
      </main>
    </div>
  )
}
