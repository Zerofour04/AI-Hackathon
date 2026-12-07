/**
 * Chat with the agent through POST /api/chat (docs/PROJECT.md §8 "Chat").
 *
 * The route answers with Server-Sent Events: "text" deltas, "action" commands,
 * then "done" or "error". Text and validated commands go to the caller as they
 * arrive; the caller runs each command through guardCommand (useShowroom).
 */
import { parseAgentCommand } from '../actions/agentActions'
import type { Command, ShowroomState } from '../actions/commands'
import type { Project } from '../data/types'

export interface ChatTurn {
  role: 'user' | 'assistant'
  content: string
}

export interface ChatContext {
  projects: Project[]
  state: ShowroomState
}

export interface ChatHandlers {
  onText: (delta: string) => void
  onCommand: (command: Command) => void
}

/** A failure with a short message for the visitor. */
export class ChatError extends Error {}

/** The agent reads at most the last 20 messages; the route accepts 40. */
const MAX_TURNS = 20
/** Length limit of one message in the route (ChatMessage.content). */
const MAX_CONTENT = 4000

export interface SseEvent {
  event: string
  data: string
}

/**
 * Splits the complete events off a Server-Sent Events buffer; "rest" is the incomplete tail.
 * Lines end with LF or CRLF; a CR at the end of a chunk stays in "rest" until its LF arrives.
 */
export function splitSse(buffer: string): { events: SseEvent[]; rest: string } {
  const blocks = buffer.replace(/\r\n/g, '\n').split('\n\n')
  const rest = blocks.pop() ?? ''
  const events = blocks.map((block) => {
    let event = 'message'
    const data: string[] = []
    for (const line of block.split('\n')) {
      if (line.startsWith('event:')) event = line.slice(6).trim()
      else if (line.startsWith('data:')) data.push(line.slice(5).replace(/^ /, ''))
    }
    return { event, data: data.join('\n') }
  })
  return { events, rest }
}

/** The first `max` code points of `text`: the route counts code points, and half an emoji is invalid. */
const firstCodePoints = (text: string, max: number) => Array.from(text).slice(0, max).join('')

/** The request: the chat, the open project if the backend knows it, and its tour step. */
function requestBody(history: ChatTurn[], { projects, state }: ChatContext) {
  const openId = state.tour?.projectId ?? state.selectedId
  // Dummy projects are not in the backend: the route would answer 404.
  const open = projects.find((p) => p.manifest.id === openId && p.origin === 'api')
  const step = open && state.tour ? open.manifest.steps[state.tour.stepIndex] : undefined
  return {
    messages: history
      .filter((turn) => turn.content.trim() !== '')
      .slice(-MAX_TURNS)
      .map((turn) => ({ role: turn.role, content: firstCodePoints(turn.content, MAX_CONTENT) })),
    prototype_id: open?.manifest.id ?? null,
    demo_state: step ? { current_step: step.id } : {},
  }
}

/**
 * Sends the chat to the agent and streams the answer into the handlers.
 * Throws ChatError (with a message for the visitor) or another Error.
 */
export async function sendMessage(
  history: ChatTurn[],
  ctx: ChatContext,
  handlers: ChatHandlers,
): Promise<void> {
  const res = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(requestBody(history, ctx)),
  })
  if (res.status === 429) throw new ChatError('Too many questions right now. Please try again later.')
  if (!res.ok || !res.body) throw new Error('POST /api/chat failed: ' + res.status)

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    const { events, rest } = splitSse(buffer + decoder.decode(value, { stream: true }))
    buffer = rest
    for (const { event, data } of events) {
      if (event === 'done') return
      if (event === 'error') throw new ChatError('Sorry, the guide could not answer. Please try again.')
      if (event === 'text') {
        const { delta } = JSON.parse(data) as { delta?: unknown }
        if (typeof delta === 'string') handlers.onText(delta)
      } else if (event === 'action') {
        const command = parseAgentCommand(JSON.parse(data))
        if (command) handlers.onCommand(command)
      }
    }
  }
  throw new Error('the chat stream ended without a done event')
}
