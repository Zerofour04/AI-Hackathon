import { makeSkin } from './planetSkins'
import { PlanetSurface } from './PlanetSurface'

/**
 * The project's planet from the map as a still picture, for places that have no preview GIF.
 * Decorative: the project name is always next to it.
 */
export function PlanetAvatar({ id, color, className }: { id: string; color: string; className?: string }) {
  return (
    <svg viewBox="-1.25 -1.25 2.5 2.5" className={className} aria-hidden>
      <circle r={1.2} fill={color} opacity={0.18} />
      <PlanetSurface skin={makeSkin(id)} r={1} clipId={`avatar-clip-${id}`} />
    </svg>
  )
}
