import type { DemoItem, Diagram, Manifest } from '../api/schemas'

export type ProjectSize = 'small' | 'medium' | 'large'

export interface Contact {
  name: string
  role: string
  email?: string
}

/**
 * Showroom data that the manifest (showroom.yaml) does not have yet.
 * Kept on the frontend until the team agrees on optional manifest fields
 * (topic, size, challenges, learnings, links, contacts).
 */
export interface ShowcaseMeta {
  topic: string
  size: ProjectSize
  challenges?: string
  /** Core technologies and themes as buzzwords, e.g. "Agents", "RAG", "Computer vision". */
  learnings: string[]
  links: { repo?: string; company?: string }
  contacts: Contact[]
}

export interface Project {
  manifest: Manifest
  meta: ShowcaseMeta
  demos: DemoItem[]
  /** Mermaid diagrams (architecture, flows) from the project's docs. */
  diagrams: Diagram[]
  /** GitHub URL the project was scanned from; used to detect duplicate submissions. */
  sourceUrl: string | null
  /** 'api': from the backend; 'dummy': local sample data, no backend calls. */
  origin: 'api' | 'dummy'
  /** Extraction time of backend data: in asset URLs, so a changed file is not served from cache. */
  version?: string
}
