/**
 * Showroom shell: header with search and topic filter, the space view (or the
 * tour of one project) in the middle, the guide chat on the right.
 * See docs/PROJECT.md §3.
 */
import { useEffect, useState } from 'react'
import { useShowroom } from '../actions/useShowroom'
import { ChatPanel } from '../chat/ChatPanel'
import { TourView } from '../demo/TourView'
import { useProjects } from '../data/useProjects'
import { DiagramViewer } from '../diagrams/DiagramViewer'
import { SpaceView } from '../space/SpaceView'
import { SubmitDialog } from '../submit/SubmitDialog'
import { DetailPanel } from './DetailPanel'
import { EventInfoCard } from './EventInfoCard'
import { WelcomeDialog } from './WelcomeDialog'
import { welcomeAlreadySeen } from './welcomeStorage'
import { Header } from './Header'

/** The QR code at the event links to /?add=1, which opens "Add a prototype" at once. */
function openedToAdd(): boolean {
  return new URLSearchParams(window.location.search).get('add') === '1'
}

export function ShowroomShell() {
  const { projects, topics, topicColor, loading, backendOnline } = useProjects()
  const { state, run, setSearch } = useShowroom(projects)
  const [chatCollapsed, setChatCollapsed] = useState(false)
  const [submitOpen, setSubmitOpen] = useState(openedToAdd)
  const [submitted, setSubmitted] = useState<string[]>([])
  // A visitor who came to add a prototype skips the welcome screen. It is not marked as seen, so it shows next time.
  const [welcomeOpen, setWelcomeOpen] = useState(() => !openedToAdd() && !welcomeAlreadySeen())

  // Drop add=1 from the address once the dialog is open, so that a reload does not open it again.
  useEffect(() => {
    const url = new URL(window.location.href)
    if (url.searchParams.get('add') !== '1') return
    url.searchParams.delete('add')
    history.replaceState(history.state, '', url)
  }, [])

  const byId = (id: string | null) => projects.find((p) => p.manifest.id === id)
  const selected = byId(state.selectedId)
  const tourProject = state.tour ? byId(state.tour.projectId) : undefined
  const diagramProject = state.diagram ? byId(state.diagram.projectId) : undefined

  return (
    <div className="flex h-screen flex-col overflow-hidden">
      <Header
        topics={topics}
        state={state}
        run={run}
        setSearch={setSearch}
        backendOnline={backendOnline}
        onAddPrototype={() => setSubmitOpen(true)}
      />

      <main className="flex min-h-0 flex-1">
        <section className="relative min-w-0 flex-1">
          {state.tour && tourProject ? (
            <TourView project={tourProject} tour={state.tour} color={topicColor(tourProject.meta.topic)} run={run} />
          ) : (
            <>
              <SpaceView projects={projects} topics={topics} state={state} run={run} />
              {selected && <DetailPanel project={selected} color={topicColor(selected.meta.topic)} run={run} />}
              <EventInfoCard projects={projects} topicCount={topics.length} onShowWelcome={() => setWelcomeOpen(true)} />
              {loading && (
                <div className="absolute top-4 left-4 rounded-full bg-white/5 px-3 py-1 text-xs text-slate-400">
                  Loading prototypes…
                </div>
              )}
            </>
          )}
          {state.diagram && diagramProject && (
            <DiagramViewer
              diagrams={diagramProject.diagrams}
              index={state.diagram.index}
              onSelect={(index) => run({ type: 'showDiagram', id: diagramProject.manifest.id, index })}
              projectName={diagramProject.manifest.name}
              accent={topicColor(diagramProject.meta.topic)}
              onClose={() => run({ type: 'closeDiagram' })}
            />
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

      {welcomeOpen && (
        <WelcomeDialog projectCount={projects.length} topicCount={topics.length} onClose={() => setWelcomeOpen(false)} />
      )}

      {submitOpen && (
        <SubmitDialog
          projects={projects}
          submitted={submitted}
          onSubmitted={(url) => setSubmitted((s) => [...s, url])}
          run={run}
          onClose={() => setSubmitOpen(false)}
        />
      )}
    </div>
  )
}
