import { useEffect, useState } from 'react'

const reducedMotion =
  typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches

/** Seconds of orbit time; stands still while paused or with reduced motion. */
export function useOrbitClock(paused: boolean): number {
  const [time, setTime] = useState(0)

  useEffect(() => {
    if (paused || reducedMotion) return
    let frame = 0
    let last = performance.now()
    const tick = (now: number) => {
      // Cap the step so the planets don't jump after the tab was in the background.
      const dt = Math.min(0.1, (now - last) / 1000)
      last = now
      setTime((t) => t + dt)
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [paused])

  return time
}
