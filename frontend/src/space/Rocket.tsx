/**
 * A rocket that flies to the selected planet and lands on top of it.
 * From the launch pad on the first flight, afterwards from the planet it last landed on.
 * When the selection is cleared it takes off and leaves the screen.
 */
import { useEffect, useRef, useState } from 'react'
import { VIEW_H, VIEW_W } from './layout'

export interface RocketTarget {
  /** Changes when the rocket should fly somewhere else (e.g. the project id). */
  key: string
  x: number
  y: number
  /** Planet radius: the rocket lands on the surface. */
  r: number
}

interface Pose {
  x: number
  y: number
  /** Degrees; 0 = nose up. */
  angle: number
  /** 0..1, engine flame size. */
  thrust: number
  opacity: number
  landedOn: string | null
}

const LAUNCH_PAD = { x: VIEW_W * 0.06, y: VIEW_H + 60 }
const SCALE = 0.9

const reducedMotion =
  typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches

const easeInOut = (t: number) => (t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2)
const easeOut = (t: number) => 1 - (1 - t) ** 3
const lerp = (a: number, b: number, t: number) => a + (b - a) * t
const toDegrees = (rad: number) => (rad * 180) / Math.PI

/** Runs `fn` on the next frame; returns a cancel function. */
function nextFrame(fn: () => void): () => void {
  const frame = requestAnimationFrame(fn)
  return () => cancelAnimationFrame(frame)
}

function animate(duration: number, step: (t: number) => void, done?: () => void): () => void {
  let frame = 0
  const start = performance.now()
  const tick = (now: number) => {
    const t = Math.min(1, (now - start) / duration)
    step(t)
    if (t < 1) frame = requestAnimationFrame(tick)
    else done?.()
  }
  frame = requestAnimationFrame(tick)
  return () => cancelAnimationFrame(frame)
}

export function Rocket({ target }: { target: RocketTarget | null }) {
  const [pose, setPose] = useState<Pose | null>(null)
  const poseRef = useRef<Pose | null>(null)
  const show = (p: Pose | null) => {
    poseRef.current = p
    setPose(p)
  }

  const key = target?.key ?? null
  const tx = target?.x ?? 0
  const ty = target?.y ?? 0
  const tr = target?.r ?? 0

  useEffect(() => {
    const current = poseRef.current

    // Selection cleared: take off and fly away.
    if (key === null) {
      if (!current) return
      if (reducedMotion) return nextFrame(() => show(null))
      const from = { x: current.x, y: current.y }
      return animate(
        700,
        (t) => {
          const e = t * t
          show({ x: from.x, y: from.y - e * 500, angle: 0, thrust: 1, opacity: 1 - t, landedOn: null })
        },
        () => show(null),
      )
    }

    const land = { x: tx, y: ty - tr }
    if (reducedMotion) return nextFrame(() => show({ ...land, angle: 0, thrust: 0, opacity: 1, landedOn: key }))
    if (current?.landedOn === key) return

    const from = current ? { x: current.x, y: current.y } : LAUNCH_PAD
    const hover = { x: land.x, y: land.y - 70 }
    const control = { x: (from.x + hover.x) / 2, y: Math.min(from.y, hover.y) - 180 }
    const distance = Math.hypot(hover.x - from.x, hover.y - from.y)
    const duration = Math.min(1700, Math.max(1000, distance * 1.6))
    const cruise = 0.72 // share of the flight before the vertical descent

    return animate(
      duration,
      (t) => {
        if (t < cruise) {
          // Curved flight along a quadratic Bezier curve, nose along the path.
          const u = easeInOut(t / cruise)
          const x = (1 - u) ** 2 * from.x + 2 * (1 - u) * u * control.x + u ** 2 * hover.x
          const y = (1 - u) ** 2 * from.y + 2 * (1 - u) * u * control.y + u ** 2 * hover.y
          const dx = 2 * (1 - u) * (control.x - from.x) + 2 * u * (hover.x - control.x)
          const dy = 2 * (1 - u) * (control.y - from.y) + 2 * u * (hover.y - control.y)
          const heading = toDegrees(Math.atan2(dy, dx)) + 90
          // Straighten up towards the end of the cruise.
          const straighten = Math.max(0, (u - 0.75) / 0.25)
          show({ x, y, angle: lerp(heading, 0, straighten), thrust: 1, opacity: 1, landedOn: null })
        } else {
          // Vertical descent, engine throttling down.
          const u = easeOut((t - cruise) / (1 - cruise))
          show({
            x: hover.x,
            y: lerp(hover.y, land.y, u),
            angle: 0,
            thrust: 1 - u * 0.85,
            opacity: 1,
            landedOn: t >= 1 ? key : null,
          })
        }
      },
      () => show({ ...land, angle: 0, thrust: 0, opacity: 1, landedOn: key }),
    )
  }, [key, tx, ty, tr])

  if (!pose) return null
  return (
    <g
      transform={`translate(${pose.x} ${pose.y}) rotate(${pose.angle}) scale(${SCALE})`}
      opacity={pose.opacity}
      className="pointer-events-none"
      aria-hidden
    >
      {pose.landedOn && (
        <g key={pose.landedOn} className="rocket-dust">
          <ellipse cx={-14} cy={0} rx={9} ry={4} fill="#cbd5e1" opacity={0.6} />
          <ellipse cx={14} cy={0} rx={9} ry={4} fill="#cbd5e1" opacity={0.6} />
        </g>
      )}
      {pose.thrust > 0.02 && (
        <g className="rocket-flame" style={{ transform: `scaleY(${0.4 + pose.thrust * 0.8})` }}>
          <path d="M-5 0 Q0 22 5 0 Z" fill="#fb923c" />
          <path d="M-2.6 0 Q0 12 2.6 0 Z" fill="#fef08a" />
        </g>
      )}
      {/* Fins */}
      <path d="M-6 -4 L-12 3 L-12 -3 L-6 -14 Z" fill="#ef4444" />
      <path d="M6 -4 L12 3 L12 -3 L6 -14 Z" fill="#ef4444" />
      {/* Body */}
      <path d="M-6.5 -2 L-6.5 -20 Q-6.5 -33 0 -40 Q6.5 -33 6.5 -20 L6.5 -2 Z" fill="#e2e8f0" />
      <path d="M2 -2 L2 -24 Q4 -31 3.5 -35 Q6.5 -31 6.5 -20 L6.5 -2 Z" fill="#94a3b8" opacity={0.45} />
      {/* Nose */}
      <path d="M-5 -29 Q-3 -36 0 -40 Q3 -36 5 -29 Z" fill="#ef4444" />
      {/* Window */}
      <circle cy={-20} r={3.4} fill="#38bdf8" stroke="#334155" strokeWidth={1.4} />
      <circle cx={-1} cy={-21} r={1} fill="white" opacity={0.8} />
      {/* Nozzle */}
      <rect x={-4} y={-3} width={8} height={3} rx={1} fill="#64748b" />
    </g>
  )
}
