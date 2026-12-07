/**
 * Requests to the submissions API (docs/PROJECT.md §8) that need a submission's edit token,
 * sent as the X-Edit-Token header. The backend shows the token only once; the private link
 * keeps it.
 */
import { z } from 'zod'
import type { PrivateSubmission } from './privateLink'

/** An error message from the backend that can be shown as it is. */
export class SubmitError extends Error {}

/**
 * What the dialog uses of a submission. `manifest` is the whole draft as the backend keeps it:
 * PUT replaces the draft, so an edit sends every field back.
 */
export const SubmissionViewSchema = z.object({
  github_url: z.string(),
  status: z.string(),
  manifest: z.record(z.string(), z.unknown()),
  problems: z.array(z.string()),
})

export type SubmissionView = z.infer<typeof SubmissionViewSchema>

/**
 * FastAPI puts the message in `detail`: a text, a list of validation errors, or (publish)
 * an object with a general message and the problems that block publishing; the first problem
 * says more than the message.
 */
export function detailOf(body: unknown): string | null {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  const first: unknown = Array.isArray(detail) ? detail[0] : detail
  const { msg, message, problems } = (first ?? {}) as { msg?: unknown; message?: unknown; problems?: unknown }
  if (typeof msg === 'string') return msg
  if (typeof message !== 'string') return null
  const problem: unknown = Array.isArray(problems) ? problems[0] : null
  return typeof problem === 'string' ? problem : message
}

/**
 * One request about a submission, with its edit token; with a manifest, it is sent as the new
 * draft. Returns the submission as the backend has it after the request.
 */
async function request(
  { id, token }: PrivateSubmission,
  method: 'GET' | 'PUT' | 'POST',
  path = '',
  manifest?: Record<string, unknown>,
): Promise<SubmissionView> {
  const res = await fetch(`/api/submissions/${encodeURIComponent(id)}${path}`, {
    method,
    headers: manifest ? { 'X-Edit-Token': token, 'Content-Type': 'application/json' } : { 'X-Edit-Token': token },
    body: manifest ? JSON.stringify({ manifest }) : undefined,
  })
  const body: unknown = await res.json().catch(() => null)
  // The backend answers 404 for an unknown id and for a wrong token alike.
  if (res.status === 404) throw new SubmitError('This private link is not valid.')
  if (!res.ok) throw new SubmitError(detailOf(body) ?? `The server answered with HTTP ${res.status}.`)
  return SubmissionViewSchema.parse(body)
}

/** GET /api/submissions/{id}: the draft, its status and what blocks publishing. */
export const loadSubmission = (submission: PrivateSubmission) => request(submission, 'GET')

/** PUT /api/submissions/{id}: replaces the whole draft. */
export const saveManifest = (submission: PrivateSubmission, manifest: Record<string, unknown>) =>
  request(submission, 'PUT', '', manifest)

/** POST /api/submissions/{id}/publish: checks the draft and publishes it, again after edits. */
export const publishSubmission = (submission: PrivateSubmission) => request(submission, 'POST', '/publish')
