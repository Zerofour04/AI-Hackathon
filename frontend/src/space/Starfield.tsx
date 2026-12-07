import { memo } from 'react'

/** Small seeded PRNG so the stars stay in place between renders and reloads. */
function mulberry32(seed: number) {
  return () => {
    seed |= 0
    seed = (seed + 0x6d2b79f5) | 0
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

const random = mulberry32(42)
const STARS = Array.from({ length: 260 }, (_, i) => ({
  x: random() * 100,
  y: random() * 100,
  r: random() < 0.9 ? 0.6 + random() * 0.8 : 1.4 + random(),
  opacity: 0.25 + random() * 0.6,
  twinkle: i % 7 === 0,
  delay: random() * 6,
}))

/** Full-bleed background: nebula gradients plus a fixed field of stars. */
export const Starfield = memo(function Starfield() {
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden>
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_20%_20%,rgba(76,29,149,0.35),transparent_55%),radial-gradient(ellipse_at_80%_70%,rgba(14,116,144,0.28),transparent_55%),radial-gradient(ellipse_at_50%_50%,#0b1023,#04060f)]" />
      <svg className="absolute inset-0 h-full w-full">
        {STARS.map((s, i) => (
          <circle
            key={i}
            cx={`${s.x}%`}
            cy={`${s.y}%`}
            r={s.r}
            fill="white"
            opacity={s.opacity}
            className={s.twinkle ? 'star-twinkle' : undefined}
            style={s.twinkle ? { animationDelay: `${s.delay}s` } : undefined}
          />
        ))}
      </svg>
    </div>
  )
})
