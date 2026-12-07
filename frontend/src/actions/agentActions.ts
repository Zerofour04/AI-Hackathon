/**
 * Agent actions as the backend sends them ("event: action" in the /api/chat SSE
 * stream, docs/PROJECT.md §8): frontend commands in camelCase.
 *
 * Malformed actions are dropped here; ids are checked afterwards by
 * guardCommand against the manifest when the command runs.
 */
import { z } from 'zod'
import type { Command } from './commands'

/** The Command union of commands.ts as a zod schema. */
export const CommandSchema = z.discriminatedUnion('type', [
  z.object({ type: z.literal('highlight'), ids: z.array(z.string()) }),
  z.object({ type: z.literal('filter'), topic: z.string().nullable() }),
  z.object({ type: z.literal('openDetail'), id: z.string() }),
  z.object({ type: z.literal('closeDetail') }),
  z.object({ type: z.literal('startTour'), id: z.string(), stepId: z.string().optional() }),
  z.object({ type: z.literal('endTour') }),
  z.object({ type: z.literal('showStep'), id: z.string().optional(), stepId: z.string() }),
  z.object({
    type: z.literal('highlightAnchor'),
    id: z.string().optional(),
    anchorId: z.string(),
  }),
  z.object({
    type: z.literal('showDiagram'),
    id: z.string().optional(),
    index: z.number().int().nonnegative(),
  }),
  z.object({ type: z.literal('closeDiagram') }),
])

/** Validates one raw action from the stream; returns null for anything malformed. */
export function parseAgentCommand(raw: unknown): Command | null {
  const parsed = CommandSchema.safeParse(raw)
  if (!parsed.success) {
    console.warn('Dropped malformed agent action', raw)
    return null
  }
  return parsed.data
}
