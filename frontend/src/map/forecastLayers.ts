import type { GeoJSONSource, Map as MapboxMap } from 'mapbox-gl'
import type { HeatLayer, HeatmapResponse } from '../api/types'
import { colorExpression, LAYERS, toHeatmapGeoJSON, weightExpression } from './heatmap'
import { routeLayer } from './routeLayers'

const sourceId = 'corridor-forecast'
const id = (layer: HeatLayer) => 'heat-' + layer
const empty = { type: 'FeatureCollection' as const, features: [] }

export class ForecastLayers {
  private readonly map: MapboxMap
  private active: HeatLayer = 'risk'
  private fading = new Map<HeatLayer, number>()

  constructor(map: MapboxMap) {
    this.map = map
    map.addSource(sourceId, { type: 'geojson', data: empty })
    for (const layer of LAYERS) {
      map.addLayer({ id: id(layer), type: 'heatmap', source: sourceId, paint: {
        'heatmap-weight': weightExpression(layer, 0),
        'heatmap-color': colorExpression(layer),
        'heatmap-radius': ['interpolate', ['linear'], ['zoom'], 4, 20, 8, 60],
        'heatmap-opacity': layer === 'risk' ? 0.75 : 0,
        'heatmap-opacity-transition': { duration: 200, delay: 0 },
      } }, routeLayer)
    }
  }

  setData(data?: HeatmapResponse) {
    this.map.getSource<GeoJSONSource>(sourceId)!.setData(data ? toHeatmapGeoJSON(data) : empty)
  }

  select(next: HeatLayer, hour: number) {
    if (next === this.active) return
    const duration = matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 200
    this.fading.set(this.active, performance.now() + duration)
    this.fading.delete(next)
    this.map.setPaintProperty(id(next), 'heatmap-weight', weightExpression(next, hour))
    for (const layer of [this.active, next]) {
      this.map.setPaintProperty(id(layer), 'heatmap-opacity-transition', { duration, delay: 0 })
      this.map.setPaintProperty(id(layer), 'heatmap-opacity', layer === next ? 0.75 : 0)
    }
    this.active = next
  }

  paint(hour: number) {
    const apply = (layer: HeatLayer) => this.map.setPaintProperty(id(layer), 'heatmap-weight',
      weightExpression(layer, hour), { validate: false })
    apply(this.active)
    const now = performance.now()
    for (const [layer, until] of this.fading) {
      if (now < until) apply(layer)
      else this.fading.delete(layer)
    }
  }
}
