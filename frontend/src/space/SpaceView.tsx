/**
 * Main showroom area: every project is a planet orbiting the sun of its topic.
 * Size = project size, colour = topic. Hover shows the name, click opens the details.
 */
import { useMemo, useState, type KeyboardEvent } from 'react'
import type { Command, ShowroomState } from '../actions/commands'
import type { Project } from '../data/types'
import type { Topic } from '../data/useProjects'
import { layoutSystems, planetPosition, VIEW_H, VIEW_W, type PlanetLayout } from './layout'
import { PlanetSurface } from './PlanetSurface'
import { Rocket } from './Rocket'
import { Starfield } from './Starfield'
import { useOrbitClock } from './useOrbitClock'

interface Props {
  projects: Project[]
  topics: Topic[]
  state: ShowroomState
  run: (...commands: Command[]) => void
}

const ZOOM = 1.9
/** Zoom focus point, left of centre so the detail panel does not cover the planet. */
const FOCUS = { x: VIEW_W * 0.36, y: VIEW_H * 0.5 }

function matchesSearch(project: Project, search: string) {
  const q = search.trim().toLowerCase()
  if (!q) return true
  const m = project.manifest
  return [m.name, m.one_liner, m.problem, project.meta.topic, m.team.name, ...project.meta.learnings]
    .some((field) => field.toLowerCase().includes(q))
}

export function SpaceView({ projects, topics, state, run }: Props) {
  const [hoveredId, setHoveredId] = useState<string | null>(null)
  const { suns, planets } = useMemo(() => layoutSystems(projects, topics), [projects, topics])
  const t = useOrbitClock(hoveredId !== null || state.selectedId !== null)

  const selected = planets.find((p) => p.project.manifest.id === state.selectedId)
  const selectedPos = selected ? planetPosition(selected, t) : null
  // Planets may share an orbit: draw every orbit once.
  const orbits = [...new Map(planets.map((p) => [`${p.sun.topic.name}:${p.orbitR}`, p])).values()]
  const zoomTransform = selected
    ? `translate(${FOCUS.x - ZOOM * selectedPos!.x}px, ${FOCUS.y - ZOOM * selectedPos!.y}px) scale(${ZOOM})`
    : 'translate(0px, 0px) scale(1)'

  const visibleTopic = (topic: string) => !state.topicFilter || state.topicFilter === topic
  const hasHighlight = state.highlightedIds.length > 0

  return (
    <div className="relative h-full w-full overflow-hidden">
      <Starfield />
      <svg
        viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
        className="absolute inset-0 h-full w-full"
        onClick={() => state.selectedId && run({ type: 'closeDetail' })}
        role="img"
        aria-label="Showroom map: projects grouped by topic"
      >
        <defs>
          <radialGradient id="planet-light" cx="35%" cy="30%" r="70%">
            <stop offset="0%" stopColor="white" stopOpacity="0.5" />
            <stop offset="45%" stopColor="white" stopOpacity="0.08" />
            <stop offset="100%" stopColor="white" stopOpacity="0" />
          </radialGradient>
          <radialGradient id="planet-shadow" cx="70%" cy="75%" r="75%">
            <stop offset="35%" stopColor="#020617" stopOpacity="0" />
            <stop offset="100%" stopColor="#020617" stopOpacity="0.6" />
          </radialGradient>
          <radialGradient id="sun-core" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="white" stopOpacity="0.95" />
            <stop offset="60%" stopColor="white" stopOpacity="0.15" />
            <stop offset="100%" stopColor="white" stopOpacity="0" />
          </radialGradient>
          <filter id="glow" x="-100%" y="-100%" width="300%" height="300%">
            <feGaussianBlur stdDeviation="8" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
          <filter id="sun-glow" x="-200%" y="-200%" width="500%" height="500%">
            <feGaussianBlur stdDeviation="22" />
          </filter>
        </defs>

        <g
          style={{
            transform: zoomTransform,
            transformOrigin: '0 0',
            transition: 'transform 700ms cubic-bezier(0.22, 1, 0.36, 1)',
          }}
        >
          {/* Orbits */}
          {orbits.map((p) => (
            <circle
              key={`orbit-${p.sun.topic.name}-${p.orbitR}`}
              cx={p.sun.x}
              cy={p.sun.y}
              r={p.orbitR}
              fill="none"
              stroke={p.color}
              strokeOpacity={visibleTopic(p.project.meta.topic) ? 0.28 : 0}
              strokeDasharray="3 5"
              className="transition-[stroke-opacity] duration-500"
            />
          ))}

          {/* Suns */}
          {suns.map((sun) => {
            const visible = visibleTopic(sun.topic.name)
            return (
              <g
                key={sun.topic.name}
                className="cursor-pointer transition-opacity duration-500"
                opacity={visible ? 1 : 0.08}
                onClick={(e) => {
                  e.stopPropagation()
                  run({ type: 'filter', topic: state.topicFilter === sun.topic.name ? null : sun.topic.name })
                }}
              >
                <circle cx={sun.x} cy={sun.y} r={sun.r * 2.2} fill={sun.topic.color} opacity={0.35} filter="url(#sun-glow)" className="sun-pulse" />
                <circle cx={sun.x} cy={sun.y} r={sun.r} fill={sun.topic.color} />
                <circle cx={sun.x} cy={sun.y} r={sun.r} fill="url(#sun-core)" />
              </g>
            )
          })}

          {/* Planets */}
          {planets.map((p) => {
            const id = p.project.manifest.id
            const pos = planetPosition(p, t)
            const visible = visibleTopic(p.project.meta.topic)
            const highlighted = state.highlightedIds.includes(id)
            const isSelected = state.selectedId === id
            const isHovered = hoveredId === id
            const dimmed =
              !matchesSearch(p.project, state.search) || (hasHighlight && !highlighted && !isSelected)
            const showLabel = isHovered || highlighted || isSelected
            return (
              <Planet
                key={id}
                layout={p}
                x={pos.x}
                y={pos.y}
                visible={visible}
                dimmed={dimmed}
                glowing={highlighted || isSelected || isHovered}
                pulsing={highlighted}
                showLabel={showLabel}
                onHover={(on) => setHoveredId(on ? id : null)}
                onSelect={() => run({ type: 'openDetail', id })}
              />
            )
          })}

          {/* Topic labels, above the planets so orbiting planets never cover them */}
          {suns.map((sun) => (
            <g
              key={`label-${sun.topic.name}`}
              className="pointer-events-none transition-opacity duration-500"
              opacity={visibleTopic(sun.topic.name) ? 1 : 0}
            >
              <text
                x={sun.x}
                y={sun.y - sun.r - 22}
                textAnchor="middle"
                className="fill-white text-[17px] font-semibold tracking-[0.22em] uppercase"
                style={{ paintOrder: 'stroke', stroke: '#04060f', strokeWidth: 6, strokeLinejoin: 'round' }}
              >
                {sun.topic.name}
              </text>
              <text
                x={sun.x}
                y={sun.y}
                dy="0.35em"
                textAnchor="middle"
                fontSize={Math.max(13, sun.r * 0.62)}
                className="font-bold"
                fill="#04060f"
                fillOpacity={0.7}
              >
                {sun.count}
              </text>
            </g>
          ))}

          {/* Rocket last: it flies above planets and labels */}
          <Rocket
            target={
              selected && selectedPos
                ? { key: selected.project.manifest.id, x: selectedPos.x, y: selectedPos.y, r: selected.r }
                : null
            }
          />
        </g>
      </svg>
    </div>
  )
}

interface PlanetProps {
  layout: PlanetLayout
  x: number
  y: number
  visible: boolean
  dimmed: boolean
  glowing: boolean
  pulsing: boolean
  showLabel: boolean
  onHover: (on: boolean) => void
  onSelect: () => void
}

function Planet({ layout, x, y, visible, dimmed, glowing, pulsing, showLabel, onHover, onSelect }: PlanetProps) {
  const { r, color, project, skin } = layout
  const isLarge = project.meta.size === 'large'
  // Ring around large planets: back half behind the planet, front half in front of it.
  const ringBack = `M ${-r * 1.65} 0 A ${r * 1.65} ${r * 0.42} 0 0 1 ${r * 1.65} 0`
  const ringFront = `M ${-r * 1.65} 0 A ${r * 1.65} ${r * 0.42} 0 0 0 ${r * 1.65} 0`
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      onSelect()
    }
  }
  return (
    <g
      transform={`translate(${x} ${y})`}
      opacity={!visible ? 0 : dimmed ? 0.22 : 1}
      className="planet cursor-pointer transition-opacity duration-500 outline-none"
      style={{ pointerEvents: visible ? 'auto' : 'none' }}
      role="button"
      tabIndex={visible ? 0 : -1}
      aria-label={`${project.manifest.name}: ${project.manifest.one_liner}`}
      onMouseEnter={() => onHover(true)}
      onMouseLeave={() => onHover(false)}
      onFocus={() => onHover(true)}
      onBlur={() => onHover(false)}
      onClick={(e) => {
        e.stopPropagation()
        onSelect()
      }}
      onKeyDown={onKeyDown}
    >
      {/* Larger invisible hit area for small planets */}
      <circle r={Math.max(r + 8, 26)} fill="transparent" />
      {glowing && <circle r={r * 1.5} fill={color} opacity={0.35} filter="url(#glow)" />}
      {pulsing && <circle r={r + 6} fill="none" stroke={color} strokeWidth={2} className="planet-pulse" />}
      {isLarge && <path d={ringBack} fill="none" stroke={skin.accent} strokeOpacity={0.55} strokeWidth={r * 0.14} transform="rotate(-18)" />}
      <PlanetSurface skin={skin} r={r} clipId={`planet-clip-${project.manifest.id}`} />
      <circle r={r} fill="url(#planet-light)" />
      <circle r={r} fill="url(#planet-shadow)" />
      {/* Thin atmosphere in the topic colour */}
      <circle r={r + 2} fill="none" stroke={color} strokeOpacity={0.6} strokeWidth={1.6} />
      {isLarge && <path d={ringFront} fill="none" stroke={skin.accent} strokeOpacity={0.85} strokeWidth={r * 0.14} transform="rotate(-18)" />}
      <circle r={r + 5} fill="none" stroke="white" strokeWidth={2} className="planet-focus-ring" />
      {showLabel && (
        <text
          y={r + 26}
          textAnchor="middle"
          className="fill-white text-[18px] font-medium"
          style={{ paintOrder: 'stroke', stroke: '#04060f', strokeWidth: 5 }}
        >
          {project.manifest.name}
        </text>
      )}
    </g>
  )
}
