import { memo } from "react"

// Decorative wireframe, independent of monitoring data.
export const Terrain = memo(function Terrain() {
  return (
    <svg className="terrain" aria-hidden viewBox="0 0 800 740" preserveAspectRatio="none">
      <defs>
        <linearGradient id="thread" x1="0" y1="0" x2="1" y2=".2">
          <stop stopColor="#ac8aff" />
          <stop offset=".45" stopColor="#716dff" />
          <stop offset=".81" stopColor="#bb9cff" />
          <stop offset="1" stopColor="#7774ff" />
        </linearGradient>
        <radialGradient id="halo">
          <stop stopColor="white" />
          <stop offset=".15" stopColor="#cebfff" stopOpacity=".8" />
          <stop offset="1" stopColor="#866aff" stopOpacity="0" />
        </radialGradient>
        <g id="beacon">
          <circle r="39" fill="url(#halo)" />
          <circle r="16" stroke="#e2d7ff" strokeOpacity=".55" fill="none" />
          <circle r="5.5" fill="white" />
        </g>
      </defs>
      <g fill="none" stroke="url(#thread)" strokeWidth="1">
        {Array.from({ length: 76 }, (_, i) => (
          <path
            key={i}
            opacity={0.8 - i * 0.009}
            d={`M-80 ${258 + 4 * i} C160 ${100 + 6 * i} 210 ${640 - 2 * i} 490 ${366 + 2 * i} S740 ${120 + 4 * i} 900 ${218 + 7 * i}`}
          />
        ))}
        {Array.from({ length: 63 }, (_, i) => (
          <path
            key={i}
            opacity={0.86 - i * 0.011}
            d={`M-80 ${578 + 5 * i} C150 ${650 + 2 * i} 215 ${265 + i * 5} 480 ${456 + 4 * i} S820 ${618 - 5 * i} 910 ${400 + i * 3}`}
          />
        ))}
      </g>
      <g stroke="#cdc5ff" fill="none" strokeOpacity=".54" strokeDasharray="4 6">
        <path d="M-10 229Q174 65 348 418Q530 22 692 170Q590 245 566 505Q346 288 140 511" />
        <path d="M140 511Q40 342 91 246Q380 660 692 170" />
      </g>
      {[
        [91, 246],
        [140, 511],
        [348, 418],
        [566, 505],
        [692, 170],
      ].map(([x, y]) => (
        <use key={x} href="#beacon" x={x} y={y} />
      ))}
    </svg>
  )
})
