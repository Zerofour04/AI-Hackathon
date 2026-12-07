/** Collapsible card in the space view: event facts and live numbers from the showroom data. */
import { useState, type ReactNode } from 'react'
import { EVENT, eventAddress, eventDateLabel, eventMapUrl } from '../config/event'
import type { Project } from '../data/types'

interface Props {
  projects: Project[]
  topicCount: number
  onShowWelcome: () => void
}

export function EventInfoCard({ projects, topicCount, onShowWelcome }: Props) {
  const [open, setOpen] = useState(true)
  const technologies = new Set(projects.flatMap((p) => p.meta.learnings)).size

  if (!open) {
    return (
      <button
        onClick={() => setOpen(true)}
        className="fade-in absolute bottom-4 left-4 z-10 flex items-center gap-2 rounded-full border border-white/10 bg-space-900/80 px-3.5 py-2 text-sm text-slate-300 backdrop-blur hover:border-white/25 hover:text-white"
        aria-label="Show event info"
      >
        <InfoIcon />
        {EVENT.name}
      </button>
    )
  }

  return (
    <section
      className="fade-in absolute bottom-4 left-4 z-10 w-[300px] rounded-2xl border border-white/10 bg-space-900/80 p-4 shadow-xl backdrop-blur-md"
      aria-label="Event info"
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="text-[11px] font-semibold tracking-[0.16em] text-slate-400 uppercase">Event</p>
          <h2 className="mt-0.5 font-semibold text-white">{EVENT.name}</h2>
        </div>
        <button
          onClick={() => setOpen(false)}
          className="-mt-1 -mr-1 rounded-md p-1.5 text-slate-400 hover:bg-white/10 hover:text-white"
          aria-label="Collapse event info"
        >
          <svg viewBox="0 0 20 20" className="h-3.5 w-3.5 fill-current" aria-hidden>
            <path d="m4 7.5 6 6 6-6-1.1-1.1-4.9 4.9-4.9-4.9z" />
          </svg>
        </button>
      </div>

      <dl className="mt-3 space-y-1.5 text-sm">
        <Row label="Date">{eventDateLabel}</Row>
        <Row label="Location">
          <a href={eventMapUrl} target="_blank" rel="noreferrer" className="text-sky-300 hover:underline" title={eventAddress}>
            {EVENT.location.street}
            <br />
            {EVENT.location.postalCode} {EVENT.location.city}
          </a>
        </Row>
        <Row label="Host">{EVENT.host}</Row>
        <Row label="Organizer">{EVENT.organizer}</Row>
      </dl>

      <div className="mt-3 grid grid-cols-3 gap-2 border-t border-white/10 pt-3 text-center">
        <Stat value={projects.length} label="prototypes" />
        <Stat value={topicCount} label="topics" />
        <Stat value={technologies} label="technologies" />
      </div>

      <button onClick={onShowWelcome} className="mt-3 text-xs text-slate-400 underline-offset-2 hover:text-white hover:underline">
        How does Houston.ai work?
      </button>
    </section>
  )
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex gap-3">
      <dt className="w-[72px] shrink-0 text-slate-500">{label}</dt>
      <dd className="text-slate-200">{children}</dd>
    </div>
  )
}

function Stat({ value, label }: { value: number; label: string }) {
  return (
    <div>
      <div className="text-lg leading-tight font-semibold text-white">{value}</div>
      <div className="text-[11px] text-slate-400">{label}</div>
    </div>
  )
}

function InfoIcon() {
  return (
    <svg viewBox="0 0 20 20" className="h-4 w-4 fill-current" aria-hidden>
      <path d="M10 2a8 8 0 1 1 0 16 8 8 0 0 1 0-16Zm0 1.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13ZM9.25 9h1.5v5h-1.5V9Zm.75-3a1 1 0 1 1 0 2 1 1 0 0 1 0-2Z" />
    </svg>
  )
}
