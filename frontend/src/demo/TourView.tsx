/**
 * Guided demo of one project: screenshots with highlight regions (captured mode)
 * or the running app in an iframe (live mode). The chat stays visible next to it.
 */
import { useEffect } from 'react'
import type { Command, TourState } from '../actions/commands'
import type { Project } from '../data/types'
import { CapturedStage } from './CapturedStage'
import { LiveStage } from './LiveStage'

interface Props {
  project: Project
  tour: TourState
  color: string
  run: (...commands: Command[]) => void
}

export function TourView({ project, tour, color, run }: Props) {
  const { manifest: m } = project
  const steps = m.steps
  const step = steps[tour.stepIndex]
  const prev = steps[tour.stepIndex - 1]
  const next = steps[tour.stepIndex + 1]

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return
      if (e.key === 'ArrowRight' && next) run({ type: 'showStep', stepId: next.id })
      if (e.key === 'ArrowLeft' && prev) run({ type: 'showStep', stepId: prev.id })
      if (e.key === 'Escape') run({ type: 'endTour' })
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [next, prev, run])

  if (!step) return null

  return (
    <div className="flex h-full flex-col bg-space-950">
      <div className="flex items-center gap-4 border-b border-white/10 px-6 py-3">
        <button
          onClick={() => run({ type: 'endTour' })}
          className="flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-sm text-slate-300 hover:bg-white/10 hover:text-white"
        >
          <svg viewBox="0 0 20 20" className="h-4 w-4 fill-current" aria-hidden>
            <path d="m12.5 4-6 6 6 6 1.1-1.1-4.9-4.9 4.9-4.9z" />
          </svg>
          Showroom
        </button>
        <div className="h-5 w-px bg-white/10" />
        <span className="h-2.5 w-2.5 rounded-full" style={{ background: color }} />
        <h2 className="font-semibold">{m.name}</h2>
        <span className="text-sm text-slate-400">{m.one_liner}</span>
      </div>

      <div className="flex min-h-0 flex-1 items-center justify-center p-6">
        {m.demo.mode === 'live' ? (
          <LiveStage project={project} step={step} anchorId={tour.anchorId ?? step.anchor ?? null} color={color} />
        ) : (
          <CapturedStage project={project} step={step} stepIndex={tour.stepIndex} color={color} />
        )}
      </div>

      <div className="border-t border-white/10 bg-space-900/80 px-6 py-4">
        <div className="mx-auto flex max-w-4xl items-center gap-6">
          <button
            onClick={() => prev && run({ type: 'showStep', stepId: prev.id })}
            disabled={!prev}
            className="rounded-xl border border-white/15 px-4 py-2.5 text-sm font-medium hover:bg-white/10 disabled:opacity-30"
          >
            ← Back
          </button>

          <div key={step.id} className="fade-in min-w-0 flex-1">
            <div className="mb-1 text-xs font-semibold tracking-[0.14em] uppercase" style={{ color }}>
              Step {tour.stepIndex + 1} of {steps.length}
            </div>
            <h3 className="text-lg font-semibold text-white">{step.title}</h3>
            <p className="text-[15px] leading-relaxed text-slate-300">{step.explanation}</p>
          </div>

          <div className="flex flex-col items-end gap-3">
            <div className="flex gap-1.5" role="tablist" aria-label="Tour steps">
              {steps.map((s, i) => (
                <button
                  key={s.id}
                  role="tab"
                  aria-selected={i === tour.stepIndex}
                  aria-label={`Step ${i + 1}: ${s.title}`}
                  onClick={() => run({ type: 'showStep', stepId: s.id })}
                  className="h-2 rounded-full transition-all"
                  style={{ width: i === tour.stepIndex ? 24 : 8, background: i === tour.stepIndex ? color : 'rgba(255,255,255,0.2)' }}
                />
              ))}
            </div>
            {next ? (
              <button
                onClick={() => run({ type: 'showStep', stepId: next.id })}
                className="rounded-xl px-5 py-2.5 text-sm font-semibold text-space-950 hover:brightness-110"
                style={{ background: color }}
              >
                Next →
              </button>
            ) : (
              <button
                onClick={() => run({ type: 'endTour' })}
                className="rounded-xl px-5 py-2.5 text-sm font-semibold text-space-950 hover:brightness-110"
                style={{ background: color }}
              >
                Finish tour
              </button>
            )}
          </div>
        </div>

        {project.demos.length > 0 && (
          <div className="mx-auto mt-3 flex max-w-4xl flex-wrap items-center gap-2 text-sm">
            <span className="text-slate-500">More material:</span>
            {project.demos.map((d) => {
              const href = d.url ?? d.file_url
              return href ? (
                <a key={d.id} href={href} target="_blank" rel="noreferrer" className="rounded-full bg-white/5 px-3 py-1 text-sky-300 hover:bg-white/10">
                  {d.title} <span className="text-slate-500">({d.kind})</span>
                </a>
              ) : null
            })}
          </div>
        )}
      </div>
    </div>
  )
}
