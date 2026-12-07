/**
 * Agent actions as the backend sends them (`event: action` in the /api/chat SSE
 * stream, docs/PROJECT.md §8), mapped to frontend commands.
 *
 * Unknown or malformed actions are dropped here; ids are checked afterwards by
 * `guardCommand` against the manifest.
 */
import { z } from 'zod'
import type { Command } from './commands'

export const AgentActionSchema = z.discriminatedUnion('type', [
  // Agreed in docs/PROJECT.md §5
  z.object({ type: z.literal('show_step'), step_id: z.string() }),
  z.object({ type: z.literal('highlight_anchor'), anchor_id: z.string() }),
  // Proposed, not yet agreed with the agent owner
  z.object({ type: z.literal('show_diagram'), diagram_index: z.number().int().nonnegative() }),
  // Stretch (concierge): recommend_prototypes
  z.object({ type: z.literal('recommend_prototypes'), prototype_ids: z.array(z.string()) }),
])

export type AgentAction = z.infer<typeof AgentActionSchema>

/** Converts one raw action from the stream; returns [] for anything unknown. */
export function agentActionToCommands(raw: unknown): Command[] {
  const parsed = AgentActionSchema.safeParse(raw)
  if (!parsed.success) {
    console.warn('Dropped unknown agent action', raw)
    return []
  }
  const action = parsed.data
  switch (action.type) {
    case 'show_step':
      return [{ type: 'showStep', stepId: action.step_id }]
    case 'highlight_anchor':
      return [{ type: 'highlightAnchor', anchorId: action.anchor_id }]
    case 'show_diagram':
      return [{ type: 'showDiagram', index: action.diagram_index }]
    case 'recommend_prototypes':
      return [{ type: 'highlight', ids: action.prototype_ids }]
  }
}
