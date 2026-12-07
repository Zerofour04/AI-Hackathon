/** Thin fetch wrappers around the backend API. All routes live under /api. */
import { z } from 'zod'
import {
  DiagramSchema,
  type Diagram,
  DemoItemSchema,
  ManifestSchema,
  PrototypeSummarySchema,
  type DemoItem,
  type Manifest,
  type PrototypeSummary,
} from './schemas'

async function getJson<T>(path: string, schema: z.ZodType<T>): Promise<T> {
  const res = await fetch(`/api${path}`)
  if (!res.ok) throw new Error(`GET /api${path} failed: ${res.status}`)
  return schema.parse(await res.json())
}

export const fetchPrototypes = (): Promise<PrototypeSummary[]> =>
  getJson('/prototypes', z.array(PrototypeSummarySchema))

export const fetchManifest = (id: string): Promise<Manifest> =>
  getJson(`/prototypes/${encodeURIComponent(id)}`, ManifestSchema)

export const fetchDemos = (id: string): Promise<DemoItem[]> =>
  getJson(`/prototypes/${encodeURIComponent(id)}/demos`, z.array(DemoItemSchema))

/** Mermaid diagrams from the context bundle (the rest of the bundle is for the agent). */
export const fetchDiagrams = (id: string): Promise<Diagram[]> =>
  getJson(
    `/prototypes/${encodeURIComponent(id)}/context`,
    z.object({ diagrams: z.array(DiagramSchema) }).transform((bundle) => bundle.diagrams),
  )

export const assetUrl =(prototypeId: string, path: string): string =>
  `/api/assets/${encodeURIComponent(prototypeId)}/${path}`

export type EventType =
  | 'tour_started'
  | 'step_viewed'
  | 'question_asked'
  | 'limit_stated'
  | 'tour_completed'
  | 'drop_off'
  | 'handover_requested'

/** Fire-and-forget event logging; failures never affect the UI. */
export function logEvent(event: {
  prototype_id: string
  type: EventType
  step_id?: string
  visitor_id?: string
  payload?: Record<string, unknown>
}): void {
  fetch('/api/events', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(event),
  }).catch(() => {})
}
