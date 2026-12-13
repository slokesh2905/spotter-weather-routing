import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import type { PlanResponse } from '../api/types'
import { RouteCards } from './RouteCards'

it('renders a single short route with its warning, recommendation and unknown weather', () => {
  const plan: PlanResponse = {
    recommendation: { route_id: 'a', reason: 'Only one distinct route was available.' },
    warnings: ['Only 1 distinct route(s) found for this trip.'],
    routes: [{
      id: 'a', name: 'Route A', rank: 1, recommended: true, source: 'mapbox',
      distance_mi: 8, duration_s: 720, arrival: '2026-12-14T12:12:00Z',
      geometry: { type: 'LineString', coordinates: [[-81.78, 24.55], [-81.67, 24.59]] },
      timeline: [0, 720], checkpoints: [],
      summary: { has_no_travel: false, avg_risk: null,
        miles_by_level: { low: 0, moderate: 0, high: 0, severe: 0, no_travel: 0, unknown: 8 } },
    }],
  }
  const html = renderToStaticMarkup(<RouteCards plan={plan} selectedId="a" onSelect={() => {}} />)
  expect(html).toContain(plan.warnings[0])
  expect(html).toContain(plan.recommendation.reason)
  expect(html).toContain('aria-pressed="true"')
  expect(html).toContain('0h 12m')
  expect(html).toContain('Unknown 8')
})
