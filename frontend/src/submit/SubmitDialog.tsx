/**
 * "Add a prototype": paste a GitHub link. Checks the link while typing and
 * blocks repositories that are already in the showroom or were submitted in
 * this session.
 *
 * Visual only for now: submitting is simulated. Later it calls
 * POST /api/submissions (docs/PROJECT.md §8) in `submitRepository`.
 */
import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react'
import type { Command } from '../actions/commands'
import type { Project } from '../data/types'
import { checkDuplicate, parseGithubUrl, type KnownRepo, type RepoRef } from './githubUrl'

interface Props {
  projects: Project[]
  /** Repositories submitted in this session (kept by the shell while the page is open). */
  submitted: string[]
  onSubmitted: (canonicalUrl: string) => void
  run: (...commands: Command[]) => void
  onClose: () => void
}

type Phase = { step: 'edit' } | { step: 'sending' } | { step: 'done'; ref: RepoRef }

/** Placeholder for the backend call. */
async function submitRepository(ref: RepoRef): Promise<void> {
  console.info('Simulated submission', ref.canonicalUrl)
  await new Promise((resolve) => setTimeout(resolve, 1200))
}

export function SubmitDialog({ projects, submitted, onSubmitted, run, onClose }: Props) {
  const [input, setInput] = useState('')
  const [phase, setPhase] = useState<Phase>({ step: 'edit' })

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && phase.step !== 'sending' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose, phase.step])

  const known = useMemo<KnownRepo[]>(
    () => [
      ...projects.flatMap((p) =>
        p.sourceUrl
          ? [{ url: p.sourceUrl, label: p.manifest.name, source: 'showroom' as const, projectId: p.manifest.id }]
          : [],
      ),
      ...submitted.map((url) => ({
        url,
        label: url.replace('https://github.com/', ''),
        source: 'submitted' as const,
      })),
    ],
    [projects, submitted],
  )

  const ref = input.trim() ? parseGithubUrl(input) : null
  const check = ref ? checkDuplicate(ref, known) : null
  const canSubmit = ref !== null && check?.kind !== 'duplicate' && phase.step === 'edit'

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (!ref || !canSubmit) return
    setPhase({ step: 'sending' })
    await submitRepository(ref)
    onSubmitted(ref.canonicalUrl)
    setPhase({ step: 'done', ref })
  }

  function reset() {
    setInput('')
    setPhase({ step: 'edit' })
  }

  return (
    <div
      className="fade-in fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-6 backdrop-blur-sm"
      onClick={() => phase.step !== 'sending' && onClose()}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="submit-title"
        className="w-full max-w-xl overflow-hidden rounded-2xl border border-white/10 bg-space-900 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="h-1 bg-gradient-to-r from-sky-400 via-violet-400 to-emerald-400" />
        <div className="flex items-start justify-between gap-4 px-6 pt-5">
          <div>
            <h2 id="submit-title" className="text-xl font-semibold text-white">
              Add a prototype
            </h2>
            <p className="mt-1 text-sm leading-relaxed text-slate-400">
              Paste the GitHub link of your repository. We scan it and prepare the showroom entry. A{' '}
              <code className="text-slate-300">showroom.yaml</code> in the repository is optional and improves the result.
            </p>
          </div>
          <button
            onClick={onClose}
            disabled={phase.step === 'sending'}
            className="-mr-2 rounded-full p-2 text-slate-400 hover:bg-white/10 hover:text-white disabled:opacity-30"
            aria-label="Close"
          >
            ✕
          </button>
        </div>

        <div className="px-6 pt-5 pb-6">
          {phase.step === 'done' ? (
            <Done ref_={phase.ref} onAnother={reset} onClose={onClose} />
          ) : (
            <form onSubmit={onSubmit}>
              <label
                htmlFor="github-url"
                className="mb-1.5 block text-xs font-semibold tracking-[0.14em] text-slate-400 uppercase"
              >
                GitHub repository
              </label>
              <input
                id="github-url"
                autoFocus
                value={input}
                onChange={(e) => setInput(e.target.value)}
                disabled={phase.step === 'sending'}
                placeholder="https://github.com/team/prototype"
                spellCheck={false}
                autoComplete="off"
                className="w-full rounded-xl border border-white/10 bg-white/5 px-4 py-3 font-mono text-sm placeholder:text-slate-600 focus:border-violet-400/60 focus:outline-none disabled:opacity-50"
              />
              <p className="mt-1.5 text-xs text-slate-500">
                Monorepo? Link the folder: <span className="font-mono">…/tree/main/apps/my-prototype</span>
              </p>

              <div className="mt-4 min-h-[3.5rem]" aria-live="polite">
                {input.trim() && !ref && (
                  <Notice tone="error">
                    This is not a GitHub repository link. Expected:{' '}
                    <span className="font-mono">github.com/owner/repo</span>
                  </Notice>
                )}
                {check?.kind === 'duplicate' &&
                  (check.match.source === 'showroom' ? (
                    <Notice tone="error">
                      Already in the showroom as <strong className="text-white">{check.match.label}</strong>.{' '}
                      {check.match.projectId && (
                        <button
                          type="button"
                          className="underline hover:text-white"
                          onClick={() => {
                            run({ type: 'openDetail', id: check.match.projectId as string })
                            onClose()
                          }}
                        >
                          Show it
                        </button>
                      )}
                    </Notice>
                  ) : (
                    <Notice tone="error">You already submitted this repository. Our team is reviewing it.</Notice>
                  ))}
                {check?.kind === 'sameRepo' && ref && (
                  <Notice tone="warn">
                    This repository already has {check.matches.length === 1 ? 'an entry' : 'entries'}:{' '}
                    {check.matches.map((m) => m.label).join(', ')}. Submit only if{' '}
                    {ref.subdir ? (
                      <>
                        the folder <span className="font-mono">{ref.subdir}</span> is a different prototype
                      </>
                    ) : (
                      'it is a different prototype'
                    )}
                    .
                  </Notice>
                )}
                {check?.kind === 'new' && ref && (
                  <Notice tone="ok">
                    <span className="font-mono">
                      {ref.owner}/{ref.repo}
                    </span>
                    {ref.subdir && (
                      <>
                        {' '}
                        · folder <span className="font-mono">{ref.subdir}</span>
                      </>
                    )}
                    {ref.ref && (
                      <>
                        {' '}
                        · branch <span className="font-mono">{ref.ref}</span>
                      </>
                    )}
                  </Notice>
                )}
              </div>

              <div className="mt-2 flex items-center justify-end gap-3">
                {phase.step === 'sending' && (
                  <span className="flex items-center gap-2 text-sm text-slate-400">
                    <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-600 border-t-violet-400" />
                    Sending…
                  </span>
                )}
                <button
                  type="submit"
                  disabled={!canSubmit}
                  className="rounded-xl bg-violet-500 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-violet-400 disabled:opacity-40"
                >
                  Submit repository
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  )
}

function Done({ ref_, onAnother, onClose }: { ref_: RepoRef; onAnother: () => void; onClose: () => void }) {
  return (
    <div className="text-center">
      <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-emerald-400/15 text-2xl text-emerald-300">
        ✓
      </div>
      <h3 className="mt-3 text-lg font-semibold text-white">Repository received</h3>
      <p className="mx-auto mt-1 max-w-sm text-sm leading-relaxed text-slate-400">
        <span className="font-mono text-slate-300">
          {ref_.owner}/{ref_.repo}
          {ref_.subdir ? `/${ref_.subdir}` : ''}
        </span>{' '}
        will be scanned. Our team reviews the entry before it appears in the showroom.
      </p>
      <div className="mt-5 flex justify-center gap-3">
        <button onClick={onAnother} className="rounded-xl border border-white/15 px-4 py-2 text-sm hover:bg-white/10">
          Submit another
        </button>
        <button
          onClick={onClose}
          className="rounded-xl bg-violet-500 px-4 py-2 text-sm font-semibold text-white hover:bg-violet-400"
        >
          Done
        </button>
      </div>
    </div>
  )
}

function Notice({ tone, children }: { tone: 'ok' | 'warn' | 'error'; children: ReactNode }) {
  const styles = {
    ok: 'border-emerald-400/30 bg-emerald-400/5 text-emerald-200',
    warn: 'border-amber-400/30 bg-amber-400/5 text-amber-200',
    error: 'border-rose-400/30 bg-rose-400/5 text-rose-200',
  }[tone]
  return <div className={`rounded-lg border px-3 py-2 text-sm leading-relaxed ${styles}`}>{children}</div>
}
