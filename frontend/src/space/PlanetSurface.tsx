import { memo } from 'react'
import type { PlanetSkin } from './planetSkins'

/** Surface of one planet, clipped to its circle. */
export const PlanetSurface = memo(function PlanetSurface({ skin, r, clipId }: { skin: PlanetSkin; r: number; clipId: string }) {
  return (
    <>
      <clipPath id={clipId}>
        <circle r={r} />
      </clipPath>
      <g clipPath={`url(#${clipId})`}>
        <circle r={r} fill={skin.base} />
        <g transform={`scale(${r}) rotate(${skin.tilt})`}>
          {skin.shapes.map((s, i) =>
            s.type === 'ellipse' ? (
              <ellipse
                key={i}
                cx={s.cx}
                cy={s.cy}
                rx={s.rx}
                ry={s.ry}
                fill={s.fill}
                opacity={s.opacity}
                transform={s.rotate ? `rotate(${s.rotate} ${s.cx} ${s.cy})` : undefined}
              />
            ) : (
              <g key={i}>
                <circle cx={s.cx} cy={s.cy} r={s.r} fill={s.fill} opacity={0.75} />
                <circle cx={s.cx - s.r * 0.15} cy={s.cy - s.r * 0.15} r={s.r} fill="none" stroke={s.rim} strokeWidth={0.03} />
              </g>
            ),
          )}
        </g>
      </g>
    </>
  )
})
