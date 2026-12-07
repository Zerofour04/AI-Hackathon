import type { DemoItem, Manifest } from '../api/schemas'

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
  learnings?: string
  links: { repo?: string; company?: string }
  contacts: Contact[]
}

export interface Project {
  manifest: Manifest
  meta: ShowcaseMeta
  demos: DemoItem[]
  /** 'api': from the backend; 'dummy': local sample data, no backend calls. */
  origin: 'api' | 'dummy'
}
