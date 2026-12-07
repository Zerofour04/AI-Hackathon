/** Remembers that the welcome screen was seen (a flag in localStorage, no personal data). */
const SEEN_KEY = 'houston.welcomeSeen.v1'

export function welcomeAlreadySeen(): boolean {
  try {
    return localStorage.getItem(SEEN_KEY) === '1'
  } catch {
    return false
  }
}

export function markWelcomeSeen(): void {
  try {
    localStorage.setItem(SEEN_KEY, '1')
  } catch {
    // Storage blocked: the welcome screen just shows again next time.
  }
}
