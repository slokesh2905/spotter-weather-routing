import { useState } from 'react'
import type { LevelName, PlanResponse, RouteResult } from '../api/types'
import { formatDuration, formatEta, LEVEL_COLORS, LEVEL_LABELS } from '../lib/risk'
import { fineHover, routeColor } from '../map/routeLayers'

const miles = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 })
const levels = Object.keys(LEVEL_LABELS) as LevelName[]

function RiskBreakdown({ route }: { route: RouteResult }) {
  const { miles_by_level: amounts, avg_risk, has_no_travel } = route.summary
  const segments = levels.filter(level => amounts[level] > 0)
  const unknown = route.checkpoints.filter(point => point.level === 'unknown').length
  return <>
    <span className="risk-bar" aria-hidden="true">{segments.map(level => (
      <span key={level} style={{ flexGrow: amounts[level], backgroundColor: LEVEL_COLORS[level] }}
        title={LEVEL_LABELS[level] + ': ' + miles.format(amounts[level]) + ' mi'} />
    ))}</span>
    <span className="risk-caption">{segments.map(level => LEVEL_LABELS[level] + ' ' + miles.format(amounts[level])).join(' · ')} mi</span>
    <span className="average-risk">Average risk <b>{avg_risk?.toFixed(2) ?? 'Unknown'}</b></span>
    <span className="risk-badges">
      {amounts.severe > 0 && <span className="bg-risk-severe">◆ {miles.format(amounts.severe)} mi Severe</span>}
      {has_no_travel && <span className="bg-risk-no-travel">⚠ No Travel segment</span>}
      {unknown > 0 && <span className="bg-risk-unknown text-ink">{unknown} {unknown === 1 ? 'checkpoint' : 'checkpoints'} unknown</span>}
    </span>
  </>
}

interface Props {
  plan: PlanResponse
  selectedId?: string
  onSelect(id: string): void
  hoveredId?: string
  onHover?(id?: string): void
  stagger?: boolean
}

export function RouteCards({ plan, selectedId, onSelect, hoveredId, onHover, stagger }: Props) {
  const [dismissed, setDismissed] = useState<string[]>([])
  const recommended = plan.recommendation.route_id
  const routes = [...plan.routes].sort((a, b) =>
    Number(b.id === recommended) - Number(a.id === recommended) || a.rank - b.rank)
  return <>
    {plan.warnings.filter(w => !dismissed.includes(w)).map(w => (
      <div key={w} className="warning-banner" role="status">
        <span aria-hidden="true">⚠</span><span>{w}</span>
        <button className="press" aria-label="Dismiss message" onClick={() => setDismissed([...dismissed, w])}>×</button>
      </div>
    ))}
    <ul className="route-list" aria-label="Route options">
      {routes.map((route, i) => <li key={route.id} className={stagger ? 'stagger-card' : undefined} style={{ animationDelay: i * 50 + 'ms' }}>
        <button className="route-card press" aria-pressed={selectedId === route.id} data-hovered={hoveredId === route.id}
          onPointerEnter={e => { if (e.pointerType === 'mouse' && matchMedia(fineHover).matches) onHover?.(route.id) }}
          onPointerLeave={() => onHover?.(undefined)} onClick={() => onSelect(route.id)}>
          <span className="route-heading">
            <b className="route-letter" style={{ backgroundColor: routeColor(route.id) }}>{route.id.toUpperCase()}</b>
            <strong>{route.name}</strong>
            {route.id === recommended && <b className="recommended">★ Recommended</b>}
            {route.source === 'detour' && <span className="detour-tag">alternate via detour</span>}
          </span>
          <span className="route-stats">{miles.format(route.distance_mi)} mi · {formatDuration(route.duration_s)} · arrives {formatEta(route.arrival)}</span>
          <RiskBreakdown route={route} />
          {route.id === recommended && <span className="route-reason">{plan.recommendation.reason}</span>}
          {route.id === recommended && selectedId && selectedId !== recommended &&
            <em className="route-note">You're viewing a non-recommended route.</em>}
        </button>
      </li>)}
    </ul>
  </>
}
