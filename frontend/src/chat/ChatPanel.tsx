import { useEffect, useRef, useState, type FormEvent } from 'react'
import Markdown from 'react-markdown'
import type { Command, ShowroomState } from '../actions/commands'
import type { Project } from '../data/types'
import { ChatError, sendMessage, type ChatTurn } from './sendMessage'

interface Message {
  id: number
  role: 'user' | 'assistant'
  text: string
  /** An error line: not sent back to the agent. */
  error?: boolean
}

interface Props {
  projects: Project[]
  state: ShowroomState
  run: (...commands: Command[]) => void
  collapsed: boolean
  onToggle: () => void
}

const GREETING: Message = {
  id: 0,
  role: 'assistant',
  text:
    "Hi, I'm Houston, your guide to the prototypes of this hackathon. Ask me about a topic, a technology or a project, or click a planet to get started.",
}

function suggestionsFor(state: ShowroomState, projects: Project[]): string[] {
  const current = projects.find((p) => p.manifest.id === (state.tour?.projectId ?? state.selectedId))
  const diagram = current && current.diagrams.length > 0 ? ['How does it work?'] : []
  if (state.tour && current) return ['Next step', ...diagram, 'What can it not do yet?']
  if (current) return [`Show me the ${current.manifest.name} demo`, ...diagram, 'What are the limits?']
  return ['Which projects are about AI?', 'Show me sustainability projects', 'Show all projects']
}

export function ChatPanel({ projects, state, run, collapsed, onToggle }: Props) {
  const [messages, setMessages] = useState<Message[]>([GREETING])
  const [input, setInput] = useState('')
  const [pending, setPending] = useState(false)
  const listRef = useRef<HTMLDivElement>(null)
  const nextId = useRef(1)

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages, pending])

  async function ask(text: string) {
    const question = text.trim()
    if (!question || pending) return
    setInput('')
    // The chat so far, without the greeting and error lines, plus the new question.
    const history: ChatTurn[] = [
      ...messages
        .filter((m) => m.id !== GREETING.id && !m.error)
        .map((m) => ({ role: m.role, content: m.text })),
      { role: 'user', content: question },
    ]
    setMessages((m) => [...m, { id: nextId.current++, role: 'user', text: question }])
    setPending(true)
    const replyId = nextId.current++
    // Streams the answer into one message; the first delta creates it.
    const appendText = (delta: string) =>
      setMessages((m) =>
        m.some((msg) => msg.id === replyId)
          ? m.map((msg) => (msg.id === replyId ? { ...msg, text: msg.text + delta } : msg))
          : [...m, { id: replyId, role: 'assistant', text: delta }],
      )
    try {
      await sendMessage(history, { projects, state }, { onText: appendText, onCommand: run })
    } catch (err) {
      console.error(err)
      const text = err instanceof ChatError ? err.message : 'Sorry, something went wrong. Please try again.'
      setMessages((m) => [...m, { id: nextId.current++, role: 'assistant', text, error: true }])
    } finally {
      setPending(false)
    }
  }

  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    void ask(input)
  }

  if (collapsed) {
    return (
      <aside className="flex w-14 shrink-0 flex-col items-center border-l border-white/10 bg-space-900 py-4">
        <button
          onClick={onToggle}
          className="rounded-xl bg-violet-500/20 p-2.5 text-violet-200 hover:bg-violet-500/30"
          aria-label="Open chat"
          title="Open chat"
        >
          <ChatIcon />
        </button>
      </aside>
    )
  }

  return (
    <aside className="flex w-[380px] shrink-0 flex-col border-l border-white/10 bg-space-900" aria-label="Chat with Houston">
      <div className="flex items-center justify-between border-b border-white/10 px-5 py-3.5">
        <div className="flex items-center gap-2.5">
          <span className="relative flex h-2.5 w-2.5">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />
            <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-400" />
          </span>
          <div>
            <h2 className="leading-tight font-semibold">Houston</h2>
            <p className="text-xs leading-tight text-slate-500">Your guide to the prototypes</p>
          </div>
        </div>
        <button onClick={onToggle} className="rounded-lg p-1.5 text-slate-400 hover:bg-white/10 hover:text-white" aria-label="Collapse chat">
          <svg viewBox="0 0 20 20" className="h-4 w-4 fill-current" aria-hidden>
            <path d="m7.5 4 6 6-6 6-1.1-1.1 4.9-4.9-4.9-4.9z" />
          </svg>
        </button>
      </div>

      <div ref={listRef} className="min-h-0 flex-1 space-y-3 overflow-y-auto px-4 py-4" aria-live="polite">
        {messages.map((msg) => (
          <div key={msg.id} className={`fade-in flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div
              className={`max-w-[88%] rounded-2xl px-4 py-2.5 text-[14.5px] leading-relaxed ${
                msg.role === 'user'
                  ? 'rounded-br-md bg-violet-500/90 text-white'
                  : 'chat-markdown rounded-bl-md bg-white/[0.06] text-slate-200'
              }`}
            >
              {msg.role === 'assistant' ? <AssistantMarkdown text={msg.text} /> : msg.text}
            </div>
          </div>
        ))}
        {pending && (
          <div className="flex gap-1 px-2 py-2" aria-label="Guide is typing">
            {[0, 150, 300].map((delay) => (
              <span key={delay} className="h-2 w-2 animate-bounce rounded-full bg-slate-400" style={{ animationDelay: `${delay}ms` }} />
            ))}
          </div>
        )}
      </div>

      <div className="flex flex-wrap gap-2 px-4 pb-3">
        {suggestionsFor(state, projects).map((s) => (
          <button
            key={s}
            onClick={() => void ask(s)}
            disabled={pending}
            className="rounded-full border border-white/10 bg-white/[0.03] px-3 py-1.5 text-xs text-slate-300 transition hover:border-violet-400/50 hover:text-white disabled:opacity-40"
          >
            {s}
          </button>
        ))}
      </div>

      <form onSubmit={onSubmit} className="flex gap-2 border-t border-white/10 p-4">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about a project…"
          className="min-w-0 flex-1 rounded-xl border border-white/10 bg-white/5 px-4 py-2.5 text-sm placeholder:text-slate-500 focus:border-violet-400/60 focus:outline-none"
          aria-label="Your question"
        />
        <button
          type="submit"
          disabled={pending || !input.trim()}
          className="rounded-xl bg-violet-500 px-4 text-sm font-semibold text-white transition hover:bg-violet-400 disabled:opacity-40"
        >
          Send
        </button>
      </form>
      {/* TODO (polish): consent for visitor memory, "Welcome back" banner, "Delete my data" */}
    </aside>
  )
}

/** Images are not shown: loading one would send the visitor's IP address to its host. */
const NO_IMAGES = ['img']

/** An assistant message as Markdown, without images. */
export function AssistantMarkdown({ text }: { text: string }) {
  return <Markdown disallowedElements={NO_IMAGES}>{text}</Markdown>
}

function ChatIcon() {
  return (
    <svg viewBox="0 0 20 20" className="h-5 w-5 fill-current" aria-hidden>
      <path d="M4 3h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H9l-4 3v-3H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z" />
    </svg>
  )
}
