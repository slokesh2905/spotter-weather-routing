import type { ExpressionSpecification, GeoJSONSource, Map as RouteMap } from 'mapbox-gl'
import type { FeatureCollection, LineString, Point } from 'geojson'
import type { LonLat, PlanResponse } from '../api/types'
import { LEVEL_COLORS } from '../lib/risk'

const colors: Record<string, string> = { a: '#0E7490', b: '#4338CA', c: '#1E293B' }
export function routeColor(id: string) {
  return colors[id] ?? colors.a
}

export const fineHover = '(hover: hover) and (pointer: fine)'
export const routeLayer = 'route-lines'
export const selectedLayer = 'selected-route'
export const checkpointLayer = 'route-checkpoints'

export function installRouteLayers(map: RouteMap) {
  const empty: FeatureCollection = { type: 'FeatureCollection', features: [] }
  map.addSource('routes', { type: 'geojson', data: empty })
  map.addSource('checkpoints', { type: 'geojson', data: empty })
  const layout = { 'line-cap': 'round', 'line-join': 'round' } as const
  map.addLayer({ id: routeLayer, source: 'routes', type: 'line', layout,
    paint: { 'line-color': ['get', 'color'] } })
  // Draw the selected route last where alternative geometries share a road.
  map.addLayer({ id: selectedLayer, source: 'routes', type: 'line', layout,
    filter: ['==', ['get', 'id'], ''], paint: { 'line-color': ['get', 'color'], 'line-width': 6 } })
  map.addLayer({ id: checkpointLayer, source: 'checkpoints', type: 'circle',
    paint: {
      'circle-color': ['match', ['get', 'level'], 'low', LEVEL_COLORS.low, 'moderate', LEVEL_COLORS.moderate,
        'high', LEVEL_COLORS.high, 'severe', LEVEL_COLORS.severe, 'no_travel', LEVEL_COLORS.no_travel, LEVEL_COLORS.unknown],
      'circle-stroke-color': 'white', 'circle-stroke-width': 1.5,
    } })
}

export function setRouteData(map: RouteMap, plan?: PlanResponse) {
  const routes: FeatureCollection<LineString> = { type: 'FeatureCollection', features: [] }
  const checkpoints: FeatureCollection<Point> = { type: 'FeatureCollection', features: [] }
  for (const route of plan?.routes ?? []) {
    routes.features.push({ type: 'Feature', geometry: route.geometry, properties: { id: route.id, color: routeColor(route.id) } })
    route.checkpoints.forEach((point, index) => checkpoints.features.push({
      type: 'Feature', geometry: { type: 'Point', coordinates: [point.lon, point.lat] },
      properties: { id: route.id, index, level: point.level },
    }))
  }
  map.getSource<GeoJSONSource>('routes')!.setData(routes)
  map.getSource<GeoJSONSource>('checkpoints')!.setData(checkpoints)
}

export function styleRoutes(map: RouteMap, selectedId = '', hoveredId = '') {
  const selected: ExpressionSpecification = ['==', ['get', 'id'], selectedId]
  const hovered: ExpressionSpecification = ['==', ['get', 'id'], hoveredId]
  map.setPaintProperty(routeLayer, 'line-width', ['case', selected, 6, hovered, 4.5, 3])
  map.setPaintProperty(routeLayer, 'line-opacity', ['case', selected, 1, hovered, 0.75, 0.4])
  map.setFilter(selectedLayer, selected)
  map.setPaintProperty(checkpointLayer, 'circle-radius', ['case', selected, 6, 3.6])
}

export function fitTrip(map: RouteMap, plan?: PlanResponse) {
  const coords = plan?.routes.flatMap(route => route.geometry.coordinates) ?? []
  if (!coords.length) return
  const min: LonLat = [...coords[0]]
  const max: LonLat = [...coords[0]]
  for (const [lon, lat] of coords) {
    min[0] = Math.min(min[0], lon)
    min[1] = Math.min(min[1], lat)
    max[0] = Math.max(max[0], lon)
    max[1] = Math.max(max[1], lat)
  }
  const { clientWidth, clientHeight } = map.getContainer()
  const horizontal = Math.min(144, clientWidth / 6)
  const vertical = Math.min(80, clientHeight / 6)
  // Center routes in the map visible above the mobile results sheet.
  const bottom = matchMedia('(max-width: 640px)').matches ? vertical + clientHeight * 0.32 : vertical
  map.fitBounds([min, max], { padding: { left: horizontal, right: horizontal, top: vertical, bottom },
    maxZoom: 14, duration: 0 })
}
