/**
 * Renders Mermaid source text to an SVG string.
 *
 * Mermaid is large, so it is loaded on first use only. Renders run one after
 * another because Mermaid uses global state while rendering.
 */
type MermaidApi = typeof import('mermaid').default

let mermaidPromise: Promise<MermaidApi> | null = null
let queue: Promise<unknown> = Promise.resolve()
let counter = 0

function loadMermaid(): Promise<MermaidApi> {
  mermaidPromise ??= import('mermaid').then(({ default: mermaid }) => {
    mermaid.initialize({
      startOnLoad: false,
      // Diagram text comes from third-party repos: no scripts, no click handlers, HTML sanitized.
      securityLevel: 'strict',
      suppressErrorRendering: true,
      theme: 'base',
      fontFamily: 'Inter, ui-sans-serif, system-ui, sans-serif',
      themeVariables: {
        darkMode: true,
        background: 'transparent',
        fontSize: '15px',
        primaryColor: '#1b2446',
        primaryTextColor: '#e2e8f0',
        primaryBorderColor: '#64748b',
        secondaryColor: '#111832',
        tertiaryColor: '#0a0f1f',
        lineColor: '#94a3b8',
        textColor: '#cbd5e1',
        edgeLabelBackground: '#0a0f1f',
        clusterBkg: '#0a0f1f',
        clusterBorder: '#334155',
        actorBkg: '#1b2446',
        actorBorder: '#64748b',
        actorTextColor: '#e2e8f0',
        signalColor: '#94a3b8',
        signalTextColor: '#cbd5e1',
        noteBkgColor: '#1b2446',
        noteTextColor: '#e2e8f0',
        noteBorderColor: '#64748b',
      },
      flowchart: { curve: 'basis', padding: 14 },
    })
    return mermaid
  })
  return mermaidPromise
}

/** Returns the SVG markup, or throws an Error with Mermaid's syntax message. */
export function renderMermaid(source: string): Promise<string> {
  const job = queue.then(async () => {
    const mermaid = await loadMermaid()
    await mermaid.parse(source)
    const { svg } = await mermaid.render(`mermaid-svg-${++counter}`, source)
    return svg
  })
  queue = job.catch(() => {})
  return job
}
