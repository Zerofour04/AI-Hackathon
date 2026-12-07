import { useEffect, useRef } from 'react'
import type { Step } from '../api/schemas'
import type { Project } from '../data/types'

interface Props {
  project: Project
  step: Step
  anchorId: string | null
  color: string
}

/**
 * Running prototype in an iframe. Highlighting happens inside the app via
 * showroom-bridge.js (docs/PROJECT.md §3); the shell only posts the anchor id.
 */
export function LiveStage({ project, step, anchorId, color }: Props) {
  const iframeRef = useRef<HTMLIFrameElement>(null)
  const url = project.manifest.demo.url
  const anchor = project.manifest.anchors.find((a) => a.id === anchorId)

  useEffect(() => {
    if (!url || !anchorId) return
    const target = iframeRef.current?.contentWindow
    // TODO: wait for the bridge's "ready" message before sending.
    target?.postMessage({ source: 'showroom', type: 'highlight', anchor_id: anchorId }, new URL(url).origin)
  }, [url, anchorId])

  if (!url) return <p className="text-slate-500">This prototype has no live URL.</p>

  return (
    <div className="flex h-full w-full max-w-6xl flex-col gap-3">
      {anchor && (
        <div className="fade-in flex items-center gap-2 self-start rounded-full border px-3 py-1 text-sm" style={{ borderColor: `${color}66`, color }}>
          <span className="h-2 w-2 rounded-full" style={{ background: color }} />
          Look at: {anchor.description}
        </div>
      )}
      <iframe
        ref={iframeRef}
        src={url}
        title={`${project.manifest.name}, live demo (${step.title})`}
        sandbox="allow-scripts allow-same-origin allow-forms allow-popups"
        className="min-h-0 w-full flex-1 rounded-xl border border-white/10 bg-white"
      />
    </div>
  )
}
