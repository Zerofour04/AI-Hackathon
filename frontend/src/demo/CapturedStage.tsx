import { useEffect, useRef, useState } from 'react'
import type { Step } from '../api/schemas'
import type { Project } from '../data/types'
import { stepImageUrl } from '../data/useProjects'

interface Props {
  project: Project
  step: Step
  stepIndex: number
  color: string
}

const DEFAULT_RATIO = 16 / 10

/**
 * Screenshot of a step with its highlight regions (relative coordinates 0–1).
 *
 * The image box is sized explicitly from the available space and the image's
 * aspect ratio, so regions line up and images without an intrinsic size
 * (e.g. SVGs with only a viewBox) still show up.
 */
export function CapturedStage({ project, step, stepIndex, color }: Props) {
  const areaRef = useRef<HTMLDivElement>(null)
  const [area, setArea] = useState({ w: 0, h: 0 })
  const [ratio, setRatio] = useState(DEFAULT_RATIO)
  const src = stepImageUrl(project, step, stepIndex, color)
  const [failedSrc, setFailedSrc] = useState<string | null>(null)
  const failed = src !== null && src === failedSrc

  useEffect(() => {
    const el = areaRef.current
    if (!el) return
    const observer = new ResizeObserver(([entry]) => {
      setArea({ w: entry.contentRect.width, h: entry.contentRect.height })
    })
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  const fit =
    area.w / Math.max(area.h, 1) > ratio
      ? { w: area.h * ratio, h: area.h }
      : { w: area.w, h: area.w / ratio }

  return (
    <div ref={areaRef} className="flex h-full w-full items-center justify-center">
      {!src || failed ? (
        <p className="text-slate-500">No screenshot for this step.</p>
      ) : (
        <div
          key={step.id}
          className="fade-in relative overflow-hidden rounded-xl border border-white/10 bg-space-900 shadow-2xl"
          style={{ width: fit.w, height: fit.h }}
        >
          <img
            src={src}
            alt={`${project.manifest.name}: ${step.title}`}
            className="block h-full w-full object-fill"
            onLoad={(e) => {
              const { naturalWidth: w, naturalHeight: h } = e.currentTarget
              if (w > 0 && h > 0) setRatio(w / h)
            }}
            onError={() => setFailedSrc(src)}
          />
          {step.regions.map((r, i) => (
            <div
              key={i}
              className="region-in pointer-events-none absolute rounded-lg border-2"
              style={{
                left: `${r.x * 100}%`,
                top: `${r.y * 100}%`,
                width: `${r.w * 100}%`,
                height: `${r.h * 100}%`,
                borderColor: color,
                boxShadow: `0 0 0 9999px rgba(4,6,15,0.45), 0 0 24px ${color}`,
              }}
            >
              {r.label && (
                <span
                  className={`absolute left-0 rounded-md px-2 py-1 text-xs font-semibold whitespace-nowrap text-space-950 ${
                    r.y > 0.08 ? '-top-8' : 'top-1 left-1'
                  }`}
                  style={{ background: color }}
                >
                  {r.label}
                </span>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
