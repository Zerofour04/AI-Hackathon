import type { Command, ShowroomState } from '../actions/commands'
import type { Topic } from '../data/useProjects'

interface Props {
  topics: Topic[]
  state: ShowroomState
  run: (...commands: Command[]) => void
  setSearch: (query: string) => void
  backendOnline: boolean
  onAddPrototype: () => void
}

export function Header({ topics, state, run, setSearch, backendOnline, onAddPrototype }: Props) {
  const inTour = state.tour !== null
  // Below md (phones): logo and "Add prototype" in the first row, then the search, then the topics.
  return (
    <header className="relative z-20 flex items-center gap-6 border-b border-white/10 bg-space-900/80 px-6 py-3 backdrop-blur max-md:flex-wrap max-md:gap-x-3 max-md:gap-y-2.5 max-md:px-4">
      <button
        className="flex shrink-0 items-center gap-2.5"
        onClick={() => run({ type: 'endTour' }, { type: 'closeDetail' }, { type: 'filter', topic: null }, { type: 'highlight', ids: [] })}
        title="Back to the showroom overview"
      >
        <svg viewBox="0 0 32 32" className="h-8 w-8" aria-hidden>
          <circle cx="16" cy="16" r="7" fill="#a78bfa" />
          <ellipse cx="16" cy="16" rx="14" ry="4.5" fill="none" stroke="#38bdf8" strokeWidth="1.8" transform="rotate(-20 16 16)" />
        </svg>
        <span className="text-lg font-semibold tracking-tight">
          Houston<span className="text-violet-300">.ai</span>
        </span>
      </button>

      <label className="relative w-72 shrink-0 max-md:order-last max-md:w-full">
        <span className="sr-only">Search projects</span>
        <svg viewBox="0 0 20 20" className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 fill-slate-400" aria-hidden>
          <path d="M8.5 3a5.5 5.5 0 0 1 4.38 8.83l3.65 3.64-1.06 1.06-3.64-3.65A5.5 5.5 0 1 1 8.5 3Zm0 1.5a4 4 0 1 0 0 8 4 4 0 0 0 0-8Z" />
        </svg>
        <input
          type="search"
          value={state.search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search projects, teams, problems…"
          disabled={inTour}
          className="w-full rounded-full border border-white/10 bg-white/5 py-2 pr-4 pl-9 text-sm placeholder:text-slate-500 focus:border-violet-400/60 focus:outline-none disabled:opacity-40 max-md:text-base"
        />
      </label>

      <nav className="flex min-w-0 flex-1 items-center gap-2 overflow-x-auto max-md:order-last" aria-label="Filter by topic">
        <TopicChip label="All" active={state.topicFilter === null} disabled={inTour} onClick={() => run({ type: 'filter', topic: null })} />
        {topics.map((topic) => (
          <TopicChip
            key={topic.name}
            label={topic.name}
            color={topic.color}
            active={state.topicFilter === topic.name}
            disabled={inTour}
            onClick={() => run({ type: 'filter', topic: state.topicFilter === topic.name ? null : topic.name })}
          />
        ))}
      </nav>

      {!backendOnline && (
        <span className="shrink-0 rounded-full bg-amber-400/10 px-3 py-1 text-xs text-amber-300" title="The API could not be reached">
          Offline: sample data
        </span>
      )}

      <button
        onClick={onAddPrototype}
        className="flex shrink-0 items-center gap-1.5 rounded-full border border-violet-400/40 bg-violet-500/15 px-4 py-1.5 text-sm font-medium text-violet-100 transition hover:bg-violet-500/25 max-md:ml-auto"
      >
        <span className="text-base leading-none">+</span> Add prototype
      </button>
    </header>
  )
}

function TopicChip(props: { label: string; color?: string; active: boolean; disabled: boolean; onClick: () => void }) {
  const { label, color, active, disabled, onClick } = props
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      aria-pressed={active}
      className={`flex shrink-0 items-center gap-2 rounded-full border px-3.5 py-1.5 text-sm transition-colors disabled:opacity-40 ${
        active ? 'border-white/40 bg-white/15 text-white' : 'border-white/10 text-slate-300 hover:border-white/25 hover:text-white'
      }`}
      style={active && color ? { borderColor: color, boxShadow: `0 0 16px -4px ${color}` } : undefined}
    >
      {color && <span className="h-2.5 w-2.5 rounded-full" style={{ background: color }} />}
      {label}
    </button>
  )
}
