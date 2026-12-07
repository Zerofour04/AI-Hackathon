/**
 * Private links to a submission. The backend shows a submission's edit token only once.
 * The link keeps it in the fragment (#submission=…&token=…), which the browser never
 * sends to a server, so only the holder of the link can reopen the submission.
 */

/** A submission's id with its edit token (sent as X-Edit-Token). */
export interface PrivateSubmission {
  id: string
  token: string
}

/** The link that reopens the submission in the showroom. */
export function privateLink({ id, token }: PrivateSubmission): string {
  return `${window.location.origin}/#${new URLSearchParams({ submission: id, token }).toString()}`
}

/** The submission in a private link's fragment, or null if the fragment has none. */
export function privateSubmissionFromHash(hash: string): PrivateSubmission | null {
  const params = new URLSearchParams(hash.replace(/^#/, ''))
  const id = params.get('submission')
  const token = params.get('token')
  return id && token ? { id, token } : null
}
