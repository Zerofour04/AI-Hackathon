/**
 * GitHub repository links: parsing and duplicate detection.
 * Accepts the same URLs as the backend (backend/src/showroom/ingestion/github.py):
 * https://github.com/<owner>/<repo>[/tree/<branch>[/<folder>]]
 */

const GITHUB_URL =
  /^https:\/\/github\.com\/(?<owner>[\w.-]+)\/(?<repo>[\w.-]+?)(?:\.git)?(?:\/tree\/(?<ref>[^/?#]+)(?:\/(?<subdir>[^?#]+?))?)?\/?$/

export interface RepoRef {
  owner: string
  repo: string
  ref: string | null
  subdir: string | null
  /** Same form the backend stores. */
  canonicalUrl: string
  /**
   * Identity of a prototype for duplicate checks: owner/repo plus monorepo folder,
   * lower case (GitHub names are case-insensitive), branch ignored.
   */
  key: string
  /** owner/repo, lower case: the same repository, any folder. */
  repoKey: string
}

/** Forgiving input cleanup: "github.com/a/b", "http://www.github.com/a/b/", "…?tab=readme". */
function tidy(input: string): string {
  let url = input.trim().replace(/[?#].*$/, '')
  url = url.replace(/^(https?:\/\/)?(www\.)?github\.com/i, 'https://github.com')
  return url
}

export function parseGithubUrl(input: string): RepoRef | null {
  const match = GITHUB_URL.exec(tidy(input))
  if (!match?.groups) return null
  const { owner, repo } = match.groups
  const ref = match.groups.ref ?? null
  const subdir = match.groups.subdir?.replace(/\/+$/, '') || null
  if (subdir && (subdir.startsWith('/') || subdir.split('/').includes('..'))) return null

  let canonicalUrl = `https://github.com/${owner}/${repo}`
  if (ref) canonicalUrl += `/tree/${ref}`
  if (subdir) canonicalUrl += `/${subdir}`
  const repoKey = `${owner}/${repo}`.toLowerCase()
  return {
    owner,
    repo,
    ref,
    subdir,
    canonicalUrl,
    repoKey,
    key: subdir ? `${repoKey}/${subdir.toLowerCase()}` : repoKey,
  }
}

export interface KnownRepo {
  url: string
  label: string
  /** 'showroom': already published; 'submitted': submitted from this browser. */
  source: 'showroom' | 'submitted'
  projectId?: string
}

export type DuplicateCheck =
  | { kind: 'duplicate'; match: KnownRepo }
  /** Same repository, other monorepo folder: allowed, but worth a hint. */
  | { kind: 'sameRepo'; matches: KnownRepo[] }
  | { kind: 'new' }

export function checkDuplicate(ref: RepoRef, known: KnownRepo[]): DuplicateCheck {
  const parsed = known
    .map((k) => ({ known: k, ref: parseGithubUrl(k.url) }))
    .filter((k): k is { known: KnownRepo; ref: RepoRef } => k.ref !== null)

  const exact = parsed.find((k) => k.ref.key === ref.key)
  if (exact) return { kind: 'duplicate', match: exact.known }

  const sameRepo = parsed.filter((k) => k.ref.repoKey === ref.repoKey).map((k) => k.known)
  return sameRepo.length > 0 ? { kind: 'sameRepo', matches: sameRepo } : { kind: 'new' }
}
