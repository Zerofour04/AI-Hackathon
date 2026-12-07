import { useEffect, useState, type CSSProperties } from 'react'
import { renderMermaid } from './renderMermaid'

interface Props {
  /** Mermaid source text, e.g. "flowchart LR\n  A --> B". */
  source: string
  /** Accent colour for node borders (usually the topic colour). */
  accent?: string
  /** Stretch the SVG to fill the container (viewer) instead of its natural size. */
  fit?: boolean
  className?: string
}

type RenderState =
  | { status: 'loading' }
  | { status: 'done'; svg: string }
  | { status: 'error'; message: string }

/** Renders a Mermaid diagram. Shows the source text when it has a syntax error. */
export function MermaidDiagram({ source, accent = '#a78bfa', fit = false, className = '' }: Props) {
  const [result, setResult] = useState<{ source: string; state: RenderState } | null>(null)

  useEffect(() => {
    let cancelled = false
    renderMermaid(source)
      .then((svg) => !cancelled && setResult({ source, state: { status: 'done', svg } }))
      .catch((err: unknown) => {
        if (cancelled) return
        const message = err instanceof Error ? err.message : String(err)
        setResult({ source, state: { status: 'error', message } })
      })
    return () => {
      cancelled = true
    }
  }, [source])

  // A result for an older source counts as still loading.
  const state: RenderState = result?.source === source ? result.state : { status: 'loading' }

  if (state.status === 'error') {
    return (
      <div className={`rounded-lg border border-rose-400/30 bg-rose-400/5 p-3 text-sm ${className}`}>
        <p className="font-medium text-rose-300">This diagram could not be drawn.</p>
        <p className="mt-1 text-xs text-rose-200/70">{state.message.split('\n')[0]}</p>
        <pre className="mt-2 max-h-40 overflow-auto rounded bg-black/30 p-2 text-xs text-slate-400">{source}</pre>
      </div>
    )
  }

  if (state.status === 'loading') {
    return (
      <div className={`flex items-center justify-center text-sm text-slate-500 ${className}`}>
        <span className="animate-pulse">Drawing diagram…</span>
      </div>
    )
  }

  return (
    <div
      className={`mermaid-diagram ${fit ? 'mermaid-fit' : ''} ${className}`}
      style={{ '--diagram-accent': accent } as CSSProperties}
      // SVG produced by Mermaid with securityLevel 'strict' (sanitized).
      dangerouslySetInnerHTML={{ __html: state.svg }}
    />
  )
}
