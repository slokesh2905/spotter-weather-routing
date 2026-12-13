import type { FeatureCollection, Point } from 'geojson'
import type { ExpressionSpecification } from 'mapbox-gl'
import type { HeatLayer, HeatmapResponse } from '../api/types'
import { LEVEL_COLORS } from '../lib/risk'

export const LAYERS: HeatLayer[] = ['risk', 'wind', 'rain', 'snow']
export const LAYER_MAX: Record<HeatLayer, number> = { risk: 4, wind: 60, rain: 1, snow: 3 }
export const LAYER_NAMES = { risk: 'Risk', wind: 'Wind', rain: 'Rain', snow: 'Snow' }
export const RAMPS: Record<HeatLayer, [number, string][]> = {
  risk: [[0, LEVEL_COLORS.low], [1, LEVEL_COLORS.moderate], [2, LEVEL_COLORS.high], [3, LEVEL_COLORS.severe], [4, LEVEL_COLORS.no_travel]],
  wind: [[0, '#DBEAFE'], [20, '#38BDF8'], [35, '#6366F1'], [48, '#C026D3'], [60, '#831843']],
  rain: [[0, '#DBEAFE'], [0.25, '#60A5FA'], [0.5, '#2563EB'], [0.75, '#1E3A8A'], [1, '#312E81']],
  snow: [[0, '#E0F2FE'], [0.75, '#7DD3FC'], [1.5, '#0EA5E9'], [2.25, '#0369A1'], [3, '#164E63']],
}

export function toHeatmapGeoJSON(h: HeatmapResponse): FeatureCollection<Point> {
  return { type: 'FeatureCollection', features: h.points.map((coordinates, row) => {
    const properties: Record<string, number> = {}
    for (const layer of LAYERS) {
      for (let hour = 0; hour <= 48; hour++) properties[layer + '_' + hour] = h[layer][row][hour] ?? -1
    }
    return { type: 'Feature', geometry: { type: 'Point', coordinates }, properties }
  }) }
}

export function clampHour(hour: number) {
  return Math.max(0, Math.min(48, hour))
}

export function weightExpression(layer: HeatLayer, hour: number): ExpressionSpecification {
  const h = clampHour(hour), i = Math.floor(h), f = h - i
  const current: ExpressionSpecification = ['get', layer + '_' + i]
  const blend: ExpressionSpecification = f === 0 ? current : ['+',
    ['*', 1 - f, current], ['*', f, ['get', layer + '_' + (i + 1)]]]
  return ['max', 0, ['/', blend, LAYER_MAX[layer]]]
}

export function colorExpression(layer: HeatLayer): ExpressionSpecification {
  const [[, lowColor], ...higher] = RAMPS[layer]
  const firstBand = higher[0][0] / LAYER_MAX[layer]
  const stops = higher.flatMap(([value, color]) => [value / LAYER_MAX[layer], color])
  const rgb = [1, 3, 5].map(i => parseInt(lowColor.slice(i, i + 2), 16))
  return ['interpolate', ['linear'], ['heatmap-density'], 0, 'rgba(' + rgb.join(',') + ',0)', firstBand / 2, lowColor, ...stops]
}
