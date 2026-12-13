import type { HeatLayer, LevelName } from '../api/types'
import { LAYER_MAX, LAYER_NAMES, RAMPS } from '../map/heatmap'
import { LEVEL_COLORS, LEVEL_LABELS } from '../lib/risk'

const shapes: Record<LevelName, string> = {
  low: 'M7 2a5 5 0 1 0 .01 0Z', moderate: 'M3 3h8v8H3z', high: 'M7 2l5.5 10h-11z',
  severe: 'M7 1l6 6-6 6-6-6z', no_travel: 'M7 1l5 3v6l-5 3-5-3V4z',
  unknown: 'M7 2a5 5 0 1 0 .01 0ZM7 5a2 2 0 1 1-.01 0Z',
}

export function RiskSymbol({ level }: { level: LevelName }) {
  return <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
    <path d={shapes[level]} fill={LEVEL_COLORS[level]} fillRule="evenodd" stroke="#0B2530" strokeOpacity=".35" strokeWidth=".8" />
  </svg>
}

export function Legend({ layer = 'risk' }: { layer?: HeatLayer }) {
  if (layer !== 'risk') {
    const max = LAYER_MAX[layer], unit = layer === 'wind' ? 'mph' : 'in/hr'
    const gradient = RAMPS[layer].map(([value, color]) => color + ' ' + value / max * 100 + '%').join(', ')
    return <aside className="risk-legend material" aria-label="Map legend">
      <h2>{LAYER_NAMES[layer]}</h2>
      <div className="ramp-strip" style={{ background: 'linear-gradient(90deg, ' + gradient + ')' }} />
      <div className="ramp-labels"><span>0</span><span>{max / 2}</span><span>{max} {unit}</span></div>
    </aside>
  }
  return <aside className="risk-legend material" aria-label="Map legend">
    <h2>Risk level</h2>
    {(Object.keys(LEVEL_LABELS) as LevelName[]).map(level => (
      <div key={level}><RiskSymbol level={level} />{LEVEL_LABELS[level]}</div>
    ))}
  </aside>
}
