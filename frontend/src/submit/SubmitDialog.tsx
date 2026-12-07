/**
 * "Add a prototype": paste a GitHub link. Checks the link while typing and
 * blocks repositories that are already in the showroom or were submitted in
 * this session.
 *
 * Submitting calls POST /api/submissions (docs/PROJECT.md §8): the AI harvester
 * drafts the showroom entry. A valid draft is published at once (auto-publish,
 * the backend default); a draft with problems waits for the team's review.
 */
import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react'
import { z } from 'zod'
import type { Command } from '../actions/commands'
import type { Project } from '../data/types'
import { checkDuplicate, parseGithubUrl, type KnownRepo, type RepoRef } from './githubUrl'
import { privateLink, type PrivateSubmission } from './privateLink'

interface Props {
  projects: Project[]
  /** Repositories submitted in this session (kept by the shell while the page is open). */
  submitted: string[]
  onSubmitted: (canonicalUrl: string) => void
  run: (...commands: Command[]) => void
  /** A submission opened from its private link: the dialog shows it instead of the form. */
  reopen: PrivateSubmission | null
  onClose: () => void
}

type Phase = { step: 'edit'; error?: string } | { step: 'sending' } | { step: 'done'; ref: RepoRef; published: boolean; link: string }

/** An error message from the backend that can be shown as it is. */
class SubmitError extends Error {}

/** The fields of the created submission that the dialog needs. */
const SubmissionSchema = z.object({ id: z.string(), status: z.string(), error: z.string().nullable(), edit_token: z.string() })

/** What the dialog shows of a submission reopened from its private link. */
const SubmissionViewSchema = z.object({ github_url: z.string(), status: z.string(), problems: z.array(z.string()) })

type SubmissionView = z.infer<typeof SubmissionViewSchema>

/**
 * Creates the submission; the backend harvests the repository before it answers.
 * A failed harvest also answers 201, with status "failed" and the reason in `error`.
 * Returns whether the prototype is live now ("published"), and the private link that
 * reopens the submission (the backend shows its edit token only once).
 */
async function submitRepository(ref: RepoRef): Promise<{ published: boolean; link: string }> {
  const res = await fetch('/api/submissions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ github_url: ref.canonicalUrl }),
  })
  const body: unknown = await res.json().catch(() => null)
  if (!res.ok) throw new SubmitError(detailOf(body) ?? `The server answered with HTTP ${res.status}.`)
  const submission = SubmissionSchema.parse(body)
  if (submission.status === 'failed') throw new SubmitError(submission.error ?? 'The scan failed.')
  return {
    published: submission.status === 'published',
    link: privateLink({ id: submission.id, token: submission.edit_token }),
  }
}

/** FastAPI puts the message in `detail`: a text, or a list of validation errors. */
function detailOf(body: unknown): string | null {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  const first: unknown = Array.isArray(detail) ? detail[0] : null
  const message = (first as { msg?: unknown } | null)?.msg
  return typeof message === 'string' ? message : null
}

/** Loads a submission with its edit token: GET /api/submissions/{id} with the X-Edit-Token header. */
async function loadSubmission({ id, token }: PrivateSubmission): Promise<SubmissionView> {
  const res = await fetch(`/api/submissions/${encodeURIComponent(id)}`, { headers: { 'X-Edit-Token': token } })
  const body: unknown = await res.json().catch(() => null)
  // The backend answers 404 for an unknown id and for a wrong token alike.
  if (res.status === 404) throw new SubmitError('This private link is not valid.')
  if (!res.ok) throw new SubmitError(detailOf(body) ?? `The server answered with HTTP ${res.status}.`)
  return SubmissionViewSchema.parse(body)
}

export function SubmitDialog({ projects, submitted, onSubmitted, run, reopen, onClose }: Props) {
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
    let result: { published: boolean; link: string }
    try {
      result = await submitRepository(ref)
    } catch (err) {
      const error = err instanceof SubmitError ? err.message : 'The server cannot be reached.'
      setPhase({ step: 'edit', error: `${error} Please try again later.` })
      return
    }
    onSubmitted(ref.canonicalUrl)
    setPhase({ step: 'done', ref, ...result })
  }

  function reset() {
    setInput('')
    setPhase({ step: 'edit' })
  }

  return (
    <div
      className="fade-in fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-6 backdrop-blur-sm max-md:p-0"
      onClick={() => phase.step !== 'sending' && onClose()}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="submit-title"
        className="w-full max-w-xl overflow-hidden rounded-2xl border border-white/10 bg-space-900 shadow-2xl max-md:rounded-none"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="h-1 bg-gradient-to-r from-sky-400 via-violet-400 to-emerald-400" />
        <div className="flex items-start justify-between gap-4 px-6 pt-5">
          <div>
            <h2 id="submit-title" className="text-xl font-semibold text-white">
              {reopen ? 'Your submission' : 'Add a prototype'}
            </h2>
            {!reopen && (
              <p className="mt-1 text-sm leading-relaxed text-slate-400">
                Paste the GitHub link of your repository. We scan it and prepare the showroom entry. A{' '}
                <code className="text-slate-300">showroom.yaml</code> in the repository is optional and improves the result.
              </p>
            )}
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
          {reopen ? (
            <Reopened submission={reopen} onClose={onClose} />
          ) : phase.step === 'done' ? (
            <Done ref_={phase.ref} published={phase.published} link={phase.link} onAnother={reset} onClose={onClose} />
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
                onChange={(e) => {
                  setInput(e.target.value)
                  setPhase({ step: 'edit' })
                }}
                disabled={phase.step === 'sending'}
                placeholder="https://github.com/team/prototype"
                spellCheck={false}
                autoComplete="off"
                className="w-full rounded-xl border border-white/10 bg-white/5 px-4 py-3 font-mono text-sm placeholder:text-slate-600 focus:border-violet-400/60 focus:outline-none disabled:opacity-50 max-md:text-base"
              />
              <p className="mt-1.5 text-xs text-slate-500">
                Monorepo? Link the folder: <span className="font-mono">…/tree/main/apps/my-prototype</span>
              </p>

              <div className="mt-4 min-h-[3.5rem]" aria-live="polite">
                {phase.step === 'edit' && phase.error && <Notice tone="error">{phase.error}</Notice>}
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
                    <Notice tone="error">You already submitted this repository.</Notice>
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
                    Our AI reads the repository (up to 2 minutes)…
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

function Done(props: { ref_: RepoRef; published: boolean; link: string; onAnother: () => void; onClose: () => void }) {
  const { ref_, published, link, onAnother, onClose } = props
  return (
    <div className="text-center">
      <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-emerald-400/15 text-2xl text-emerald-300">
        ✓
      </div>
      <h3 className="mt-3 text-lg font-semibold text-white">
        {published ? 'Your prototype is live in the showroom now.' : 'Draft created.'}
      </h3>
      <p className="mx-auto mt-1 max-w-sm text-sm leading-relaxed text-slate-400">
        <span className="font-mono text-slate-300">
          {ref_.owner}/{ref_.repo}
          {ref_.subdir ? `/${ref_.subdir}` : ''}
        </span>{' '}
        {published
          ? 'was scanned, and our AI wrote its showroom entry. Reload the page to see its planet.'
          : 'was scanned, and our AI drafted its showroom entry. The team reviews it before it is published.'}
      </p>
      <PrivateLinkBox link={link} />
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

/** The private link to the submission, with a copy button: the edit token is shown only once. */
function PrivateLinkBox({ link }: { link: string }) {
  const [copy, setCopy] = useState<'idle' | 'done' | 'failed'>('idle')
  // Promise.resolve() also turns a missing clipboard API (a page without HTTPS) into a failure.
  const copyLink = () =>
    Promise.resolve()
      .then(() => navigator.clipboard.writeText(link))
      .then(
        () => setCopy('done'),
        () => setCopy('failed'),
      )
  return (
    <div className="mt-4 rounded-lg border border-white/10 bg-white/5 p-3 text-left">
      <label htmlFor="private-link" className="block text-xs leading-relaxed text-slate-400">
        Keep this private link. It reopens your submission, and anyone who has it can change the entry.
      </label>
      <div className="mt-2 flex gap-2">
        <input
          id="private-link"
          readOnly
          value={link}
          onFocus={(e) => e.currentTarget.select()}
          className="min-w-0 flex-1 rounded-md border border-white/10 bg-black/30 px-2 py-1.5 font-mono text-xs text-slate-300"
        />
        <button type="button" onClick={copyLink} className="shrink-0 rounded-md border border-white/15 px-3 text-xs hover:bg-white/10">
          {copy === 'done' ? 'Copied' : 'Copy'}
        </button>
      </div>
      {copy === 'failed' && <p className="mt-1.5 text-xs text-amber-300">This browser blocks copying. Select the link and copy it.</p>}
    </div>
  )
}

/** A submission reopened from its private link: whether it is live, and what blocks publishing. */
function Reopened({ submission, onClose }: { submission: PrivateSubmission; onClose: () => void }) {
  const [view, setView] = useState<SubmissionView | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let current = true
    loadSubmission(submission).then(
      (loaded) => {
        if (current) setView(loaded)
      },
      (err) => {
        if (current) setError(err instanceof SubmitError ? err.message : 'The server cannot be reached.')
      },
    )
    return () => {
      current = false
    }
  }, [submission])

  if (error) return <Notice tone="error">{error}</Notice>
  if (!view) return <p className="text-sm text-slate-400">Loading your submission…</p>
  return (
    <div className="space-y-3">
      <p className="font-mono text-sm text-slate-300">{view.github_url.replace('https://github.com/', '')}</p>
      {view.status === 'published' ? (
        <Notice tone="ok">Your prototype is live in the showroom.</Notice>
      ) : (
        <Notice tone="warn">Draft: the team reviews it before it is published.</Notice>
      )}
      {view.problems.length > 0 && (
        <div className="text-sm leading-relaxed text-slate-300">
          <p className="text-xs font-semibold tracking-[0.14em] text-slate-400 uppercase">What blocks publishing</p>
          <ul className="mt-1.5 list-disc space-y-1 pl-5">
            {view.problems.map((problem) => (
              <li key={problem}>{problem}</li>
            ))}
          </ul>
          <p className="mt-2 text-slate-400">To fix it, send this private link to the team.</p>
        </div>
      )}
      <div className="flex justify-end">
        <button onClick={onClose} className="rounded-xl bg-violet-500 px-4 py-2 text-sm font-semibold text-white hover:bg-violet-400">
          Close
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
