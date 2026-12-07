import type { ReactNode } from 'react'
import type { Command } from '../actions/commands'
import type { Project } from '../data/types'

interface Props {
  project: Project
  color: string
  run: (...commands: Command[]) => void
}

/** Facts about one project, readable in under five minutes. */
export function DetailPanel({ project, color, run }: Props) {
  const { manifest: m, meta } = project
  return (
    <aside
      key={m.id}
      className="panel-slide-in absolute top-4 right-4 bottom-4 z-10 flex w-[440px] flex-col overflow-hidden rounded-2xl border border-white/10 bg-space-900/90 shadow-2xl backdrop-blur-md"
      aria-label={`Details: ${m.name}`}
    >
      <div className="h-1 shrink-0" style={{ background: `linear-gradient(90deg, ${color}, transparent)` }} />
      <div className="flex items-start justify-between gap-4 px-6 pt-5">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="rounded-full px-2.5 py-1 font-medium" style={{ background: `${color}22`, color }}>
            {meta.topic}
          </span>
          <span className="rounded-full bg-white/5 px-2.5 py-1 text-slate-300 capitalize">{m.status}</span>
          <span className="rounded-full bg-white/5 px-2.5 py-1 text-slate-300">
            {m.demo.mode === 'live' ? 'Live demo' : 'Screenshot tour'}
          </span>
        </div>
        <button
          onClick={() => run({ type: 'closeDetail' })}
          className="-mt-1 -mr-2 rounded-full p-2 text-slate-400 hover:bg-white/10 hover:text-white"
          aria-label="Close details"
        >
          <svg viewBox="0 0 20 20" className="h-4 w-4 fill-current" aria-hidden>
            <path d="M4.7 3.6 10 8.9l5.3-5.3 1.1 1.1-5.3 5.3 5.3 5.3-1.1 1.1-5.3-5.3-5.3 5.3-1.1-1.1 5.3-5.3-5.3-5.3z" />
          </svg>
        </button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-6 pb-6">
        <h2 className="mt-3 text-2xl font-semibold tracking-tight text-white">{m.name}</h2>
        <p className="mt-2 text-[15px] leading-relaxed text-slate-300">{m.one_liner}</p>

        <button
          onClick={() => run({ type: 'startTour', id: m.id })}
          className="mt-5 flex w-full items-center justify-center gap-2 rounded-xl px-4 py-3 font-semibold text-space-950 transition hover:brightness-110"
          style={{ background: color, boxShadow: `0 8px 30px -10px ${color}` }}
        >
          <svg viewBox="0 0 20 20" className="h-4 w-4 fill-current" aria-hidden>
            <path d="M6 4.5v11l9-5.5z" />
          </svg>
          Start tour · {m.steps.length} steps
        </button>

        <Section title="Goal">{m.problem}</Section>
        <Section title="Challenges">{meta.challenges}</Section>
        <Section title="Learnings">{meta.learnings}</Section>

        <Section title="What it can't do yet">
          <ul className="space-y-1.5">
            {m.limits.map((limit) => (
              <li key={limit} className="flex gap-2">
                <span className="mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full bg-amber-400" />
                {limit}
              </li>
            ))}
          </ul>
        </Section>

        <Section title="Made for">
          <div className="flex flex-wrap gap-1.5">
            {m.audience.map((a) => (
              <span key={a} className="rounded-md bg-white/5 px-2 py-0.5 text-sm text-slate-300">
                {a}
              </span>
            ))}
          </div>
        </Section>

        {(meta.links.repo || meta.links.company) && (
          <Section title="Links">
            <div className="flex flex-col gap-1.5">
              {meta.links.repo && <ExternalLink href={meta.links.repo}>Repository</ExternalLink>}
              {meta.links.company && <ExternalLink href={meta.links.company}>Company</ExternalLink>}
            </div>
          </Section>
        )}

        <Section title="Contact">
          <ul className="space-y-2">
            {meta.contacts.length === 0 && (
              <li>
                {m.team.name}
                {m.team.contact && <span className="text-slate-400"> · {m.team.contact}</span>}
              </li>
            )}
            {meta.contacts.map((c) => (
              <li key={c.name}>
                <span className="text-white">{c.name}</span>
                <span className="text-slate-400"> · {c.role}</span>
                {c.email && (
                  <a href={`mailto:${c.email}`} className="block text-sm text-sky-300 hover:underline">
                    {c.email}
                  </a>
                )}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-slate-500">Team: {m.team.name}</p>
        </Section>
      </div>
    </aside>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-6">
      <h3 className="mb-2 text-xs font-semibold tracking-[0.14em] text-slate-400 uppercase">{title}</h3>
      <div className="text-[15px] leading-relaxed text-slate-200">
        {children ?? <span className="text-slate-500 italic">Not provided yet.</span>}
      </div>
    </section>
  )
}

function ExternalLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-sky-300 hover:underline">
      {children}
      <span className="truncate text-xs text-slate-500">{href.replace(/^https?:\/\//, '')}</span>
    </a>
  )
}
