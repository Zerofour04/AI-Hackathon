/**
 * Solar-system layout: one sun per topic, projects orbit their topic's sun.
 * Deterministic (no physics), so planets keep their place between reloads.
 */
import type { Topic } from '../data/useProjects'
import type { Project, ProjectSize } from '../data/types'
import { makeSkin, type PlanetSkin } from './planetSkins'

export const VIEW_W = 1240
export const VIEW_H = 800

/**
 * Sun radius grows with the number of projects on a log scale and reaches its
 * maximum at SUN_FULL_AT projects: 1 -> 20, 3 -> 29, 10 -> 40, 30 -> 50, 100+ -> 60.
 */
const SUN_MIN_R = 20
const SUN_MAX_R = 60
const SUN_FULL_AT = 100
export const sunRadius = (count: number) =>
  SUN_MIN_R +
  (SUN_MAX_R - SUN_MIN_R) * Math.min(1, Math.log(Math.max(1, count)) / Math.log(SUN_FULL_AT))

const PLANET_R: Record<ProjectSize, number> = { small: 18, medium: 25, large: 33 }

/** At most this many orbits per sun; more projects share orbits. */
const MAX_RINGS = 5
const RING_GAP = 40

export interface SunLayout {
  topic: Topic
  x: number
  y: number
  r: number
  count: number
}

export interface PlanetLayout {
  project: Project
  sun: SunLayout
  /** Topic colour: atmosphere, glow, orbit. */
  color: string
  skin: PlanetSkin
  r: number
  orbitR: number
  baseAngle: number
  /** Radians per second; planets on one orbit share it, so they never collide. */
  speed: number
}

export function layoutSystems(projects: Project[], topics: Topic[]) {
  const n = topics.length
  const cx = VIEW_W / 2
  const cy = VIEW_H / 2 - 10
  const suns: SunLayout[] = topics.map((topic, i) => {
    const angle = -Math.PI / 2 + Math.PI / n + (i * 2 * Math.PI) / n
    const [rx, ry] = n === 1 ? [0, 0] : n === 2 ? [300, 0] : [370, 205]
    const count = projects.filter((p) => p.meta.topic === topic.name).length
    return { topic, x: cx + rx * Math.cos(angle), y: cy + ry * Math.sin(angle), r: sunRadius(count), count }
  })

  const planets: PlanetLayout[] = suns.flatMap((sun) => {
    const members = projects
      .filter((p) => p.meta.topic === sun.topic.name)
      .sort((a, b) => a.manifest.id.localeCompare(b.manifest.id))
    const rings = Math.min(MAX_RINGS, members.length)
    // Many planets per system: shrink them a bit so shared orbits stay readable.
    const scale = members.length > 10 ? Math.max(0.5, Math.sqrt(10 / members.length)) : 1
    return members.map((project, i) => {
      const ring = i % rings
      const slot = Math.floor(i / rings)
      const perRing = Math.ceil((members.length - ring) / rings)
      return {
        project,
        sun,
        color: sun.topic.color,
        skin: makeSkin(project.manifest.id),
        r: PLANET_R[project.meta.size] * scale,
        orbitR: sun.r + 46 + ring * RING_GAP,
        baseAngle: ring * 2.4 + sun.x / 300 + (slot * 2 * Math.PI) / perRing,
        speed: 0.09 / (1 + ring * 0.45),
      }
    })
  })

  return { suns, planets }
}

export function planetPosition(p: PlanetLayout, t: number) {
  const angle = p.baseAngle + p.speed * t
  return { x: p.sun.x + p.orbitR * Math.cos(angle), y: p.sun.y + p.orbitR * Math.sin(angle) }
}
