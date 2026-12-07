/**
 * Welcome screen on the first visit: what the event is and how to use Houston.ai.
 */
import { useEffect, type ReactNode } from 'react'
import { EVENT, eventDateLabel, PRODUCT_NAME } from '../config/event'
import { markWelcomeSeen } from './welcomeStorage'

interface Props {
  projectCount: number
  topicCount: number
  onClose: () => void
}

export function WelcomeDialog({ projectCount, topicCount, onClose }: Props) {
  const close = () => {
    markWelcomeSeen()
    onClose()
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  return (
    <div className="fade-in fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-6 backdrop-blur-sm" onClick={close}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="welcome-title"
        className="relative w-full max-w-2xl overflow-hidden rounded-3xl border border-white/10 bg-space-900 shadow-2xl max-md:max-h-full max-md:overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Decorative planet */}
        <div
          className="pointer-events-none absolute -top-24 -right-24 h-64 w-64 rounded-full opacity-60"
          style={{ background: 'radial-gradient(circle at 35% 35%, #c4b5fd, #7c3aed 45%, #1e1b4b 75%)' }}
          aria-hidden
        />
        <div
          className="pointer-events-none absolute top-10 right-6 h-16 w-[300px] rotate-[-18deg] rounded-[50%] border-2 border-sky-300/40"
          aria-hidden
        />

        <div className="relative px-10 pt-10 pb-8 max-md:px-6 max-md:pt-8 max-md:pb-6">
          <p className="text-xs font-semibold tracking-[0.2em] text-violet-300 uppercase">
            {EVENT.name} · {eventDateLabel}
          </p>
          <h2 id="welcome-title" className="mt-2 text-4xl font-semibold tracking-tight text-white">
            Welcome to Houston<span className="text-violet-300">.ai</span>
          </h2>
          <p className="mt-3 max-w-md text-[15px] leading-relaxed text-slate-300">
            {projectCount} prototypes from {topicCount} topics, built at the {EVENT.name} in {EVENT.location.cityShort}.
            {` ${PRODUCT_NAME}`} shows what each team built, how it works and what it cannot do yet, even when the team is not here.
          </p>

          <ol className="mt-7 grid grid-cols-3 gap-3 max-md:grid-cols-1">
            <Hint number={1} title="Pick a planet">
              Every planet is a prototype, grouped around the sun of its topic. Click one to see the details.
            </Hint>
            <Hint number={2} title="Ask Houston">
              The chat on the right answers questions, finds projects by technology and starts guided tours.
            </Hint>
            <Hint number={3} title="Add your prototype">
              Built something too? Paste your GitHub link under “Add prototype”.
            </Hint>
          </ol>

          <div className="mt-8 flex items-center justify-between gap-4 max-md:flex-col-reverse max-md:items-stretch">
            <p className="text-xs text-slate-500">
              Hosted by {EVENT.host} · Organized by {EVENT.organizer}
            </p>
            <button
              onClick={close}
              autoFocus
              className="rounded-xl bg-violet-500 px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-violet-500/30 transition hover:bg-violet-400"
            >
              Explore the prototypes
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

function Hint({ number, title, children }: { number: number; title: string; children: ReactNode }) {
  return (
    <li className="rounded-2xl border border-white/10 bg-white/[0.03] p-4">
      <span className="flex h-7 w-7 items-center justify-center rounded-full bg-violet-500/20 text-sm font-semibold text-violet-200">
        {number}
      </span>
      <h3 className="mt-3 text-sm font-semibold text-white">{title}</h3>
      <p className="mt-1 text-[13px] leading-relaxed text-slate-400">{children}</p>
    </li>
  )
}
