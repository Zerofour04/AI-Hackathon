import { useEffect, useMemo, useState } from 'react'
import { assetUrl, fetchDemos, fetchDiagrams, fetchManifest, fetchPrototypes } from '../api/client'
import type { DemoItem, Diagram, Manifest, PrototypeSummary, Step } from '../api/schemas'
import {
  DEFAULT_META,
  DUMMY_PROJECTS,
  META_FOR_API_PROTOTYPES,
  placeholderScreen,
} from './dummyProjects'
import { normalizeLearnings } from './learningTags'
import type { Project } from './types'

/** Show the local sample projects next to the ones from the backend. */
const INCLUDE_DUMMY_PROJECTS = true

/**
 * Dev only: `?stress=100` adds that many generated projects (80% in topic "AI"),
 * to check the layout with many projects.
 */
function stressProjects(): Project[] {
  if (!import.meta.env.DEV) return []
  const count = Number(new URLSearchParams(window.location.search).get('stress') ?? 0)
  const sizes = ['small', 'medium', 'large'] as const
  return Array.from({ length: Math.min(count, 300) }, (_, i) => {
    const base = DUMMY_PROJECTS[i % DUMMY_PROJECTS.length]
    const id = `stress-${i + 1}`
    const topic = i % 10 < 8 ? 'AI' : i % 2 ? 'Finance' : 'Sustainability'
    return {
      ...base,
      sourceUrl: null,
      manifest: { ...base.manifest, id, name: `Project ${i + 1}` },
      meta: { ...base.meta, topic, size: sizes[i % 3] },
    }
  })
}

/** Accent colours, assigned to topics in alphabetical order. */
const TOPIC_PALETTE = ['#38bdf8', '#a78bfa', '#34d399', '#f472b6', '#fbbf24', '#fb923c']

export interface Topic {
  name: string
  color: string
}

export interface ProjectData {
  projects: Project[]
  topics: Topic[]
  topicColor: (topic: string) => string
  loading: boolean
  /** False when the backend could not be reached; only dummy data is shown then. */
  backendOnline: boolean
}

/** A backend prototype as a showroom project; no requests. */
export function apiProject(
  summary: PrototypeSummary,
  manifest: Manifest,
  demos: DemoItem[],
  diagrams: Diagram[],
): Project {
  const meta = META_FOR_API_PROTOTYPES[summary.id] ?? DEFAULT_META
  const repo = meta.links.repo ?? summary.source.url ?? undefined
  return {
    manifest,
    demos,
    diagrams,
    sourceUrl: summary.source.url ?? null,
    // The manifest's topic wins: the agent filters by it, and the guard checks it.
    meta: { ...meta, topic: manifest.topic || meta.topic, links: { ...meta.links, repo } },
    origin: 'api',
    version: summary.source.extracted_at,
  }
}

async function loadApiProjects(): Promise<Project[]> {
  const summaries = await fetchPrototypes()
  return Promise.all(
    summaries.map(async (summary) => {
      const [manifest, demos, diagrams] = await Promise.all([
        fetchManifest(summary.id),
        fetchDemos(summary.id).catch(() => []),
        fetchDiagrams(summary.id).catch(() => []),
      ])
      return apiProject(summary, manifest, demos, diagrams)
    }),
  )
}

export function useProjects(): ProjectData {
  const [apiProjects, setApiProjects] = useState<Project[]>([])
  const [loading, setLoading] = useState(true)
  const [backendOnline, setBackendOnline] = useState(true)

  useEffect(() => {
    let cancelled = false
    loadApiProjects()
      .then((loaded) => !cancelled && setApiProjects(loaded))
      .catch((err) => {
        console.warn('Backend not reachable, showing sample data only.', err)
        if (!cancelled) setBackendOnline(false)
      })
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [])

  return useMemo(() => {
    const apiIds = new Set(apiProjects.map((p) => p.manifest.id))
    const dummies = INCLUDE_DUMMY_PROJECTS
      ? DUMMY_PROJECTS.filter((p) => !apiIds.has(p.manifest.id))
      : []
    // Buzzwords from any source are mapped onto the fixed tag list.
    const projects = [...apiProjects, ...dummies, ...stressProjects()].map((p) => ({
      ...p,
      meta: { ...p.meta, learnings: normalizeLearnings(p.meta.learnings) },
    }))
    const topics = [...new Set(projects.map((p) => p.meta.topic))]
      .sort((a, b) => a.localeCompare(b))
      .map((name, i) => ({ name, color: TOPIC_PALETTE[i % TOPIC_PALETTE.length] }))
    const colors = new Map(topics.map((t) => [t.name, t.color]))
    const topicColor = (topic: string) => colors.get(topic) ?? '#94a3b8'
    return { projects, topics, topicColor, loading, backendOnline }
  }, [apiProjects, loading, backendOnline])
}

/** URL of a captured step's image: backend asset, or a generated placeholder for dummies. */
export function stepImageUrl(project: Project, step: Step, index: number, accent: string): string | null {
  if (!step.image) return null
  if (project.origin === 'dummy') return placeholderScreen(step.title, index + 1, accent)
  return assetUrl(project.manifest.id, step.image, project.version)
}
