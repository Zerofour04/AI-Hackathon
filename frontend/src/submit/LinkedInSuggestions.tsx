/**
 * LinkedIn suggestions of the opt-in people search (docs/PROJECT.md §8). The harvester adds a
 * link labelled "<name> (LinkedIn, unconfirmed)" for an author whose profile it could only
 * guess. The submitter confirms it, which makes the label "<name> (LinkedIn)", or removes it.
 * Each decision saves the draft (PUT) and publishes it again, so that a live entry shows the
 * change at once; a draft that cannot be published keeps the decision.
 */
import { useState } from 'react'
import { z } from 'zod'
import type { PrivateSubmission } from './privateLink'
import { SubmitError, loadSubmission, publishSubmission, saveManifest, type SubmissionView } from './submissionApi'

/** The end of a suggestion's label: the same check as `is_unconfirmed` in backend/src/showroom/harvest.py. */
const UNCONFIRMED = '(LinkedIn, unconfirmed)'

/** The fields of a link that the dialog reads. An edit changes the raw link, so its other fields stay. */
const LinkSchema = z.object({ label: z.string(), url: z.string() })

interface Suggestion {
  /** The person's name: the label without its end. */
  name: string
  url: string
}

/** The suggestion in one raw link of the draft, or null if the link is no suggestion. */
function suggestionOf(raw: unknown): Suggestion | null {
  const link = LinkSchema.safeParse(raw)
  if (!link.success || !link.data.label.endsWith(UNCONFIRMED)) return null
  return { name: link.data.label.slice(0, -UNCONFIRMED.length).trim(), url: link.data.url }
}

/** The links of a draft; a draft without a list of links has none. */
function linksOf(manifest: Record<string, unknown>): unknown[] {
  return Array.isArray(manifest.links) ? manifest.links : []
}

/**
 * The draft with one decision on the suggestion with this URL: confirmed (new label) or removed.
 * Everything else stays as it is, because PUT replaces the whole draft. Null if the draft has no
 * such suggestion (any more).
 */
function decide(manifest: Record<string, unknown>, url: string, confirm: boolean): Record<string, unknown> | null {
  const links = linksOf(manifest)
  const index = links.findIndex((raw) => suggestionOf(raw)?.url === url)
  const suggestion = index < 0 ? null : suggestionOf(links[index])
  if (!suggestion) return null
  const next = confirm
    ? links.map((raw, i) => (i === index ? { ...(raw as object), label: `${suggestion.name} (LinkedIn)` } : raw))
    : links.filter((_, i) => i !== index)
  return { ...manifest, links: next }
}

interface Props {
  submission: PrivateSubmission
  view: SubmissionView
  /** Gets the submission as the backend has it after each request. */
  onChange: (view: SubmissionView) => void
}

/** One card per suggestion, with its two decisions; nothing if the draft has no suggestion. */
export function LinkedInSuggestions({ submission, view, onChange }: Props) {
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null)
  const suggestions = linksOf(view.manifest).flatMap((raw) => suggestionOf(raw) ?? [])
  if (suggestions.length === 0 && !result) return null

  async function onDecide({ name, url }: Suggestion, confirm: boolean) {
    setBusy(true)
    setResult(null)
    let saved = false
    try {
      // Read the draft again: the team may have changed it through the same private link.
      const current = await loadSubmission(submission)
      onChange(current)
      const manifest = decide(current.manifest, url, confirm)
      if (!manifest) {
        setResult({ ok: false, text: 'This suggestion was changed in the meantime.' })
        return
      }
      onChange(await saveManifest(submission, manifest))
      saved = true
      onChange(await publishSubmission(submission))
      setResult({ ok: true, text: confirm ? `Added: ${name} (LinkedIn).` : `Removed the suggestion for ${name}.` })
    } catch (err) {
      const reason = err instanceof SubmitError ? err.message : 'The server cannot be reached.'
      setResult({ ok: false, text: saved ? `Saved. Not published: ${reason}` : `Not saved: ${reason}` })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mt-4 text-left">
      <ul className="space-y-2" aria-label="LinkedIn suggestions">
        {suggestions.map((s) => (
          <li key={s.url} className="rounded-lg border border-sky-400/30 bg-sky-400/5 p-3">
            <p className="text-sm leading-relaxed text-slate-200">
              Suggested LinkedIn profile for <strong className="font-semibold text-white">{s.name}</strong> (found by AI, not confirmed)
            </p>
            <ProfileLink url={s.url} />
            <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs text-slate-400">Only confirm if this is you, or the person agreed.</p>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onDecide(s, true)}
                  className="rounded-lg bg-violet-500 px-3 py-1.5 text-xs font-semibold text-white hover:bg-violet-400 disabled:opacity-40 max-md:px-4 max-md:py-2 max-md:text-sm"
                >
                  Yes, add it
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onDecide(s, false)}
                  className="rounded-lg border border-white/15 px-3 py-1.5 text-xs text-slate-200 hover:bg-white/10 disabled:opacity-40 max-md:px-4 max-md:py-2 max-md:text-sm"
                >
                  Remove
                </button>
              </div>
            </div>
          </li>
        ))}
      </ul>
      <p aria-live="polite" className={`mt-2 text-xs ${result?.ok === false ? 'text-rose-300' : 'text-emerald-300'}`}>
        {busy ? 'Saving…' : result?.text}
      </p>
    </div>
  )
}

/**
 * The profile's address. It is a link only to an https page on linkedin.com: anyone with the
 * private link can change the URL, and the team opens that link too.
 */
function ProfileLink({ url }: { url: string }) {
  const text = url.replace(/^https?:\/\//, '')
  if (!onLinkedIn(url)) return <p className="mt-1 font-mono text-xs break-all text-slate-400">{text}</p>
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className="mt-1 inline-block font-mono text-xs break-all text-sky-300 underline hover:text-sky-200"
    >
      {text}
    </a>
  )
}

function onLinkedIn(url: string): boolean {
  try {
    const { protocol, hostname } = new URL(url)
    return protocol === 'https:' && (hostname === 'linkedin.com' || hostname.endsWith('.linkedin.com'))
  } catch {
    return false // not a URL
  }
}
