/**
 * Solar-system layout: one sun per topic, projects orbit their topic's sun.
 * Deterministic (no physics), so planets keep their place between reloads.
 */
import type { Topic } from '../data/useProjects'
import type { Project, ProjectSize } from '../data/types'

export const VIEW_W = 1240
export const VIEW_H = 800
export const SUN_R = 30

const PLANET_R: Record<ProjectSize, number> = { small: 16, medium: 23, large: 31 }

export interface SunLayout {
  topic: Topic
  x: number
  y: number
  count: number
}

export interface PlanetLayout {
  project: Project
  sun: SunLayout
  color: string
  r: number
  orbitR: number
  baseAngle: number
  /** Radians per second. */
  speed: number
}

export function layoutSystems(projects: Project[], topics: Topic[]) {
  const n = topics.length
  const cx = VIEW_W / 2
  const cy = VIEW_H / 2 - 10
  const suns: SunLayout[] = topics.map((topic, i) => {
    const angle = -Math.PI / 2 + Math.PI / n + (i * 2 * Math.PI) / n
    const [rx, ry] = n === 1 ? [0, 0] : n === 2 ? [300, 0] : [370, 205]
    return {
      topic,
      x: cx + rx * Math.cos(angle),
      y: cy + ry * Math.sin(angle),
      count: projects.filter((p) => p.meta.topic === topic.name).length,
    }
  })

  const planets: PlanetLayout[] = suns.flatMap((sun) => {
    const members = projects
      .filter((p) => p.meta.topic === sun.topic.name)
      .sort((a, b) => a.manifest.id.localeCompare(b.manifest.id))
    const gap = Math.min(46, 140 / Math.max(1, members.length))
    return members.map((project, i) => ({
      project,
      sun,
      color: sun.topic.color,
      r: PLANET_R[project.meta.size],
      orbitR: SUN_R + 62 + i * gap + PLANET_R[project.meta.size] * 0.6,
      baseAngle: i * 2.4 + sun.x / 300,
      speed: 0.09 / (1 + i * 0.45),
    }))
  })

  return { suns, planets }
}

export function planetPosition(p: PlanetLayout, t: number) {
  const angle = p.baseAngle + p.speed * t
  return { x: p.sun.x + p.orbitR * Math.cos(angle), y: p.sun.y + p.orbitR * Math.sin(angle) }
}
