/**
 * Zod schemas for the backend API (see docs/PROJECT.md §8).
 * Mirrors backend/src/showroom/manifest/schema.py and models.py: keep them in sync.
 */
import { z } from 'zod'

export const RegionSchema = z.object({
  x: z.number(),
  y: z.number(),
  w: z.number(),
  h: z.number(),
  label: z.string().nullish(),
})

export const StepSchema = z.object({
  id: z.string(),
  title: z.string(),
  explanation: z.string(),
  anchor: z.string().nullish(),
  image: z.string().nullish(),
  regions: z.array(RegionSchema).default([]),
})

export const AnchorSchema = z.object({
  id: z.string(),
  description: z.string(),
})

export const ManifestSchema = z.object({
  schema_version: z.literal(1).default(1),
  id: z.string(),
  name: z.string(),
  status: z.enum(['prototype', 'pilot']).default('prototype'),
  one_liner: z.string(),
  problem: z.string(),
  audience: z.array(z.string()),
  team: z.object({ name: z.string(), contact: z.string().nullish() }),
  demo: z.object({
    mode: z.enum(['live', 'captured']),
    url: z.string().nullish(),
    reset_url: z.string().nullish(),
  }),
  anchors: z.array(AnchorSchema).default([]),
  steps: z.array(StepSchema),
  limits: z.array(z.string()),
  /** Animated preview image: a path in the repo, served at /api/assets/{id}/{preview}. */
  preview: z.string().nullish(),
  /** Topic of the showroom map; the agent's filter commands name it. */
  topic: z.string().nullish(),
})

export const SourceSchema = z.object({
  kind: z.enum(['github', 'local']),
  url: z.string().nullish(),
  commit_sha: z.string().nullish(),
  extracted_at: z.string(),
})

export const PrototypeSummarySchema = z.object({
  id: z.string(),
  name: z.string(),
  one_liner: z.string(),
  status: z.string(),
  mode: z.enum(['live', 'captured']),
  team: z.string(),
  source: SourceSchema,
})

export const DemoItemSchema = z.object({
  id: z.number(),
  prototype_id: z.string(),
  kind: z.enum(['live', 'video', 'slides', 'screenshot', 'link']),
  title: z.string(),
  description: z.string().nullish(),
  url: z.string().nullish(),
  file_url: z.string().nullish(),
  media_type: z.string().nullish(),
  step_id: z.string().nullish(),
  position: z.number(),
})

/** A Mermaid diagram the backend extracted from the prototype's Markdown docs. */
export const DiagramSchema = z.object({
  title: z.string().nullish(),
  source_path: z.string(),
  mermaid: z.string(),
})

export type Diagram = z.infer<typeof DiagramSchema>
export type Region = z.infer<typeof RegionSchema>
export type Step = z.infer<typeof StepSchema>
export type Manifest = z.infer<typeof ManifestSchema>
export type PrototypeSummary = z.infer<typeof PrototypeSummarySchema>
export type DemoItem = z.infer<typeof DemoItemSchema>
