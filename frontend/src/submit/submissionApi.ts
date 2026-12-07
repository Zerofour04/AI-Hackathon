/**
 * Requests to the submissions API (docs/PROJECT.md §8) that need a submission's edit token,
 * sent as the X-Edit-Token header. The backend shows the token only once; the private link
 * keeps it.
 */
import { z } from 'zod'
import type { PrivateSubmission } from './privateLink'

/** An error message from the backend that can be shown as it is. */
export class SubmitError extends Error {}

/** What the dialog shows of a submission reopened from its private link. */
export const SubmissionViewSchema = z.object({ github_url: z.string(), status: z.string(), problems: z.array(z.string()) })

export type SubmissionView = z.infer<typeof SubmissionViewSchema>

/** FastAPI puts the message in `detail`: a text, or a list of validation errors. */
export function detailOf(body: unknown): string | null {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  const first: unknown = Array.isArray(detail) ? detail[0] : null
  const message = (first as { msg?: unknown } | null)?.msg
  return typeof message === 'string' ? message : null
}

/** Loads a submission with its edit token: GET /api/submissions/{id} with the X-Edit-Token header. */
export async function loadSubmission({ id, token }: PrivateSubmission): Promise<SubmissionView> {
  const res = await fetch(`/api/submissions/${encodeURIComponent(id)}`, { headers: { 'X-Edit-Token': token } })
  const body: unknown = await res.json().catch(() => null)
  // The backend answers 404 for an unknown id and for a wrong token alike.
  if (res.status === 404) throw new SubmitError('This private link is not valid.')
  if (!res.ok) throw new SubmitError(detailOf(body) ?? `The server answered with HTTP ${res.status}.`)
  return SubmissionViewSchema.parse(body)
}
