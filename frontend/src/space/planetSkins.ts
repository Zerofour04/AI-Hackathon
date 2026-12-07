/**
 * Randomised planet surfaces: banded gas giants (Jupiter, Saturn), cratered rock
 * (Mars, Mercury), ice worlds (Pluto), earth-like worlds and plain ones (Uranus),
 * each with a palette of 1 to 4 colours.
 *
 * Seeded by project id, so a project always gets the same planet.
 * Shapes are defined for a unit circle (radius 1) and scaled to the planet size.
 */
import { hashString, mulberry32 } from './random'

type SkinKind = 'banded' | 'rocky' | 'icy' | 'terran' | 'plain'

interface Palette {
  name: string
  kind: SkinKind
  colors: string[]
}

const PALETTES: Palette[] = [
  { name: 'mars', kind: 'rocky', colors: ['#b5451b', '#e07b39', '#7a2a10'] },
  { name: 'mercury', kind: 'rocky', colors: ['#8d8a87', '#b8b3ad', '#5f5c59'] },
  { name: 'moon', kind: 'rocky', colors: ['#a7a9ac'] },
  { name: 'lava', kind: 'rocky', colors: ['#3a1410', '#ff5a1f', '#ffb347'] },
  { name: 'venus', kind: 'banded', colors: ['#e8c27a', '#d4a35b'] },
  { name: 'jupiter', kind: 'banded', colors: ['#d9c7a3', '#b3875a', '#efe3cc', '#a4482e'] },
  { name: 'saturn', kind: 'banded', colors: ['#e6cf96', '#c9a862', '#f3e6c0'] },
  { name: 'neptune', kind: 'banded', colors: ['#3557c4', '#5f86e6'] },
  { name: 'toxic', kind: 'banded', colors: ['#7bd389', '#2f7d55', '#c8f5cf'] },
  { name: 'rose', kind: 'banded', colors: ['#e58aa8', '#b5527a', '#f6c7d6'] },
  { name: 'uranus', kind: 'plain', colors: ['#9fdfe6'] },
  { name: 'mint', kind: 'plain', colors: ['#9ee6c8', '#5cbf9e'] },
  { name: 'pluto', kind: 'icy', colors: ['#d9c2a9', '#8a6d5c', '#f6ece1'] },
  { name: 'europa', kind: 'icy', colors: ['#e9e3d3', '#b88f6a'] },
  { name: 'amethyst', kind: 'icy', colors: ['#6c4ab6', '#2e1c5c', '#c4b0f0'] },
  { name: 'earth', kind: 'terran', colors: ['#2a63b8', '#3f9c5a', '#f5f5f5'] },
  { name: 'ocean', kind: 'terran', colors: ['#1f7a8c', '#68c3a3'] },
  { name: 'desert', kind: 'terran', colors: ['#c98b4b', '#8f5a2e', '#f1d9a7', '#4f7f6a'] },
]

const KINDS: SkinKind[] = ['banded', 'rocky', 'icy', 'terran', 'plain']

type Shape =
  | { type: 'ellipse'; cx: number; cy: number; rx: number; ry: number; fill: string; opacity: number; rotate?: number }
  | { type: 'crater'; cx: number; cy: number; r: number; fill: string; rim: string }

export interface PlanetSkin {
  name: string
  base: string
  /** Second colour, used for rings. */
  accent: string
  /** Tilt of the whole surface in degrees (bands, caps). */
  tilt: number
  shapes: Shape[]
}

export function makeSkin(seed: string): PlanetSkin {
  const random = mulberry32(hashString(seed))
  const between = (min: number, max: number) => min + random() * (max - min)
  const pick = <T>(items: T[]): T => items[Math.floor(random() * items.length)]

  const palette = pick(PALETTES)
  // Mostly the palette's own kind, sometimes another one: more combinations.
  const kind = random() < 0.75 ? palette.kind : pick(KINDS)
  const color = (i: number) => palette.colors[i % palette.colors.length]
  const single = palette.colors.length === 1
  const shapes: Shape[] = []

  switch (kind) {
    case 'banded': {
      const bands = 3 + Math.floor(random() * 5)
      for (let i = 0; i < bands; i++) {
        shapes.push({
          type: 'ellipse',
          cx: 0,
          cy: -1 + ((i + 0.5) * 2) / bands + between(-0.05, 0.05),
          rx: 1.4,
          ry: between(0.05, 0.16),
          fill: single ? (i % 2 ? '#000' : '#fff') : color(1 + (i % Math.max(1, palette.colors.length - 1))),
          opacity: single ? 0.12 : between(0.45, 0.85),
        })
      }
      if (palette.colors.length >= 4 || random() < 0.3) {
        // A storm spot, like Jupiter's Great Red Spot
        shapes.push({ type: 'ellipse', cx: between(-0.4, 0.4), cy: between(0.15, 0.45), rx: 0.22, ry: 0.12, fill: color(3), opacity: 0.9 })
      }
      break
    }
    case 'rocky': {
      for (let i = 0; i < 2; i++) {
        shapes.push({ type: 'ellipse', cx: between(-0.5, 0.5), cy: between(-0.5, 0.5), rx: between(0.3, 0.6), ry: between(0.2, 0.4), fill: single ? '#000' : color(1), opacity: single ? 0.1 : 0.45, rotate: between(0, 180) })
      }
      const craters = 3 + Math.floor(random() * 4)
      for (let i = 0; i < craters; i++) {
        const angle = between(0, Math.PI * 2)
        const dist = Math.sqrt(random()) * 0.75
        shapes.push({ type: 'crater', cx: Math.cos(angle) * dist, cy: Math.sin(angle) * dist, r: between(0.07, 0.2), fill: single ? 'rgba(0,0,0,0.25)' : color(2), rim: 'rgba(255,255,255,0.25)' })
      }
      break
    }
    case 'icy': {
      // Pluto-like bright "heart": two lobes and a tip
      const x = between(-0.35, 0.15)
      const y = between(-0.1, 0.25)
      const heart = single ? '#fff' : color(2)
      shapes.push({ type: 'ellipse', cx: x - 0.2, cy: y - 0.12, rx: 0.3, ry: 0.27, fill: heart, opacity: single ? 0.3 : 0.9 })
      shapes.push({ type: 'ellipse', cx: x + 0.2, cy: y - 0.12, rx: 0.3, ry: 0.27, fill: heart, opacity: single ? 0.3 : 0.9 })
      shapes.push({ type: 'ellipse', cx: x, cy: y + 0.15, rx: 0.25, ry: 0.3, fill: heart, opacity: single ? 0.3 : 0.9, rotate: 0 })
      for (let i = 0; i < 3; i++) {
        shapes.push({ type: 'ellipse', cx: between(-0.8, 0.8), cy: between(0.4, 0.9) * (random() < 0.5 ? -1 : 1), rx: between(0.2, 0.45), ry: between(0.1, 0.2), fill: single ? '#000' : color(1), opacity: single ? 0.15 : 0.6, rotate: between(-30, 30) })
      }
      break
    }
    case 'terran': {
      const continents = 2 + Math.floor(random() * 3)
      for (let i = 0; i < continents; i++) {
        const cx = between(-0.7, 0.7)
        const cy = between(-0.55, 0.55)
        const land = single ? '#fff' : color(1)
        for (let j = 0; j < 3; j++) {
          shapes.push({ type: 'ellipse', cx: cx + between(-0.18, 0.18), cy: cy + between(-0.15, 0.15), rx: between(0.12, 0.3), ry: between(0.08, 0.2), fill: land, opacity: single ? 0.25 : 0.95, rotate: between(0, 180) })
        }
      }
      if (palette.colors.length >= 3) {
        shapes.push({ type: 'ellipse', cx: 0, cy: -1, rx: 0.7, ry: 0.22, fill: color(2), opacity: 0.95 })
      }
      for (let i = 0; i < 2; i++) {
        shapes.push({ type: 'ellipse', cx: between(-0.5, 0.5), cy: between(-0.6, 0.6), rx: between(0.35, 0.6), ry: 0.05, fill: '#fff', opacity: 0.3, rotate: between(-15, 15) })
      }
      break
    }
    case 'plain': {
      shapes.push({ type: 'ellipse', cx: 0, cy: between(-0.3, 0.3), rx: 1.3, ry: between(0.2, 0.35), fill: single ? '#fff' : color(1), opacity: single ? 0.12 : 0.35 })
      break
    }
  }

  return {
    name: `${palette.name}/${kind}`,
    base: color(0),
    accent: palette.colors[1] ?? palette.colors[0],
    tilt: between(-25, 25),
    shapes,
  }
}
