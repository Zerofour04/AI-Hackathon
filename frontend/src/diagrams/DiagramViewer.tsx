import { useEffect, useRef, useState, type PointerEvent, type WheelEvent } from 'react'
import type { Diagram } from '../api/schemas'
import { MermaidDiagram } from './MermaidDiagram'

interface Props {
  diagrams: Diagram[]
  index: number
  onSelect: (index: number) => void
  projectName: string
  accent: string
  onClose: () => void
}

const MIN_ZOOM = 0.3
const MAX_ZOOM = 5
const clamp = (z: number) => Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, z))

/**
 * Full-screen view of a project's diagrams with zoom (wheel, buttons) and pan (drag).
 * Controlled: the shown diagram comes from the showroom state (UI or agent command).
 * Covers the main area only (parent must be positioned), so the chat stays usable.
 */
export function DiagramViewer({ diagrams, index, onSelect, projectName, accent, onClose }: Props) {
  const [zoom, setZoom] = useState(1)
  const [offset, setOffset] = useState({ x: 0, y: 0 })
  const [showSource, setShowSource] = useState(false)
  const drag = useRef<{ x: number; y: number } | null>(null)
  const [dragging, setDragging] = useState(false)
  const diagram = diagrams[index]

  // Another diagram (tab click or agent command): start with a fresh view.
  const [shownIndex, setShownIndex] = useState(index)
  if (shownIndex !== index) {
    setShownIndex(index)
    setZoom(1)
    setOffset({ x: 0, y: 0 })
  }

  useEffect(() => {
    // Capture phase + stopImmediatePropagation: the viewer is modal, so keys must not
    // also reach the tour behind it (Esc would end the tour, arrows would change steps).
    const onKey = (e: KeyboardEvent) => {
      // Typing in the chat next to the viewer must not zoom it; Esc still closes it.
      const typing = e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement
      if (typing && e.key !== 'Escape') return
      e.stopImmediatePropagation()
      if (e.key === 'Escape') onClose()
      if (e.key === '+' || e.key === '=') setZoom((z) => clamp(z * 1.25))
      if (e.key === '-') setZoom((z) => clamp(z / 1.25))
      if (e.key === '0') resetView()
    }
    window.addEventListener('keydown', onKey, { capture: true })
    return () => window.removeEventListener('keydown', onKey, { capture: true })
  }, [onClose])

  function resetView() {
    setZoom(1)
    setOffset({ x: 0, y: 0 })
  }


  const onPointerDown = (e: PointerEvent) => {
    e.currentTarget.setPointerCapture(e.pointerId)
    drag.current = { x: e.clientX - offset.x, y: e.clientY - offset.y }
    setDragging(true)
  }
  const onPointerMove = (e: PointerEvent) => {
    if (drag.current) setOffset({ x: e.clientX - drag.current.x, y: e.clientY - drag.current.y })
  }
  const onPointerUp = () => {
    drag.current = null
    setDragging(false)
  }
  const onWheel = (e: WheelEvent) => setZoom((z) => clamp(z * Math.exp(-e.deltaY * 0.0015)))

  if (!diagram) return null

  return (
    <div
      className="fade-in absolute inset-0 z-30 flex bg-black/70 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label={`${projectName}: ${diagram.title ?? 'Diagram'}`}
      onClick={onClose}
    >
      <div
        className="flex min-w-0 flex-1 flex-col overflow-hidden rounded-2xl border border-white/10 bg-space-900 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-4 border-b border-white/10 px-5 py-3">
          <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: accent }} />
          <div className="min-w-0">
            <h2 className="truncate font-semibold text-white">
              {projectName} · {diagram.title ?? 'Diagram'}
            </h2>
            <p className="truncate text-xs text-slate-500">from {diagram.source_path}</p>
          </div>

          {diagrams.length > 1 && (
            <div className="ml-2 flex gap-1 rounded-lg bg-white/5 p-1" role="tablist">
              {diagrams.map((d, i) => (
                <button
                  key={`${d.source_path}-${i}`}
                  role="tab"
                  aria-selected={i === index}
                  onClick={() => onSelect(i)}
                  className={`rounded-md px-3 py-1 text-sm ${i === index ? 'bg-white/15 text-white' : 'text-slate-400 hover:text-white'}`}
                >
                  {d.title ?? `Diagram ${i + 1}`}
                </button>
              ))}
            </div>
          )}

          <div className="ml-auto flex items-center gap-1">
            <ToolButton label="Zoom out" onClick={() => setZoom((z) => clamp(z / 1.25))}>−</ToolButton>
            <button onClick={resetView} className="w-14 rounded-md py-1 text-center text-xs text-slate-400 hover:bg-white/10 hover:text-white" title="Reset view (0)">
              {Math.round(zoom * 100)}%
            </button>
            <ToolButton label="Zoom in" onClick={() => setZoom((z) => clamp(z * 1.25))}>+</ToolButton>
            <div className="mx-2 h-5 w-px bg-white/10" />
            <button
              onClick={() => setShowSource((s) => !s)}
              aria-pressed={showSource}
              className={`rounded-md px-3 py-1.5 text-sm ${showSource ? 'bg-white/15 text-white' : 'text-slate-400 hover:bg-white/10 hover:text-white'}`}
            >
              Source
            </button>
            <ToolButton label="Close (Esc)" onClick={onClose}>✕</ToolButton>
          </div>
        </div>

        <div className="flex min-h-0 flex-1">
          <div
            className="relative min-w-0 flex-1 cursor-grab touch-none overflow-hidden active:cursor-grabbing"
            onPointerDown={onPointerDown}
            onPointerMove={onPointerMove}
            onPointerUp={onPointerUp}
            onPointerCancel={onPointerUp}
            onWheel={onWheel}
            style={{
              backgroundImage: 'radial-gradient(rgba(148,163,184,0.12) 1px, transparent 1px)',
              backgroundSize: '22px 22px',
            }}
          >
            <div
              className="absolute inset-10"
              style={{
                transform: `translate(${offset.x}px, ${offset.y}px) scale(${zoom})`,
                transition: dragging ? 'none' : 'transform 120ms ease-out',
              }}
            >
              <MermaidDiagram key={index} source={diagram.mermaid} accent={accent} fit className="h-full w-full" />
            </div>
            <p className="pointer-events-none absolute bottom-3 left-4 text-xs text-slate-600">
              Drag to move · scroll to zoom · 0 to reset
            </p>
          </div>

          {showSource && (
            <aside className="w-[380px] shrink-0 overflow-auto border-l border-white/10 bg-space-950 p-4">
              <h3 className="mb-2 text-xs font-semibold tracking-[0.14em] text-slate-400 uppercase">Mermaid source</h3>
              <pre className="text-xs leading-relaxed whitespace-pre-wrap text-slate-300">{diagram.mermaid}</pre>
            </aside>
          )}
        </div>
      </div>
    </div>
  )
}

function ToolButton({ label, onClick, children }: { label: string; onClick: () => void; children: string }) {
  return (
    <button
      onClick={onClick}
      aria-label={label}
      title={label}
      className="flex h-8 w-8 items-center justify-center rounded-md text-lg text-slate-300 hover:bg-white/10 hover:text-white"
    >
      {children}
    </button>
  )
}
