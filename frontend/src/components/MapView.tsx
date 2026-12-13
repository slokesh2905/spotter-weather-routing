import { forwardRef, useCallback, useEffect, useMemo, useState } from 'react'
import Map, { Marker, type MapMouseEvent, type MapRef } from 'react-map-gl'
import type { Map as MapboxMap } from 'mapbox-gl'
import 'mapbox-gl/dist/mapbox-gl.css'
import type { Checkpoint, HeatLayer, HeatmapResponse, Place, PlanResponse } from '../api/types'
import { checkpointLayer, fineHover, fitTrip, installRouteLayers, routeColor, routeLayer, selectedLayer, setRouteData, styleRoutes } from '../map/routeLayers'
import { CheckpointPopup } from './CheckpointPopup'
import { Legend } from './Legend'

interface Props {
  plan?: PlanResponse
  selectedId?: string
  onSelect(id: string): void
  heatmap?: HeatmapResponse
  heatLayer: HeatLayer
  hour: number
  hoveredId?: string
  onHover?(id?: string): void
  trip?: { origin: Place; destination: Place }
  loading?: boolean
  error?: boolean
  forecastPending?: boolean
}

const token = import.meta.env.VITE_MAPBOX_TOKEN
const interactiveLayers = [routeLayer, selectedLayer, checkpointLayer]
const initialView = { longitude: -96, latitude: 38, zoom: 3 }

export const MapView = forwardRef<MapRef, Props>(function MapView({
  plan, selectedId, hoveredId, onSelect, onHover, loading, error, forecastPending, trip,
}, ref) {
  const [map, setMap] = useState<MapboxMap>()
  const [mapError, setMapError] = useState(false)
  const [open, setOpen] = useState<{ plan: PlanResponse; routeId: string; routeName: string; point: Checkpoint }>()
  const selected = selectedId ?? plan?.recommendation.route_id
  const labels = useMemo(() => (plan?.routes ?? []).flatMap(route => {
    const labelTime = route.duration_s * (route.id === 'a' ? 0.58 : route.id === 'b' ? 0.42 : 0.5)
    const i = route.timeline.findIndex(t => t >= labelTime)
    if (i < 1) return []
    const a = route.geometry.coordinates[i - 1], b = route.geometry.coordinates[i]
    const fraction = (labelTime - route.timeline[i - 1]) / (route.timeline[i] - route.timeline[i - 1])
    return [{ id: route.id, lon: a[0] + (b[0] - a[0]) * fraction, lat: a[1] + (b[1] - a[1]) * fraction }]
  }), [plan])
  if (open && (open.plan !== plan || open.routeId !== selected)) setOpen(undefined)
  const closePopup = useCallback(() => {
    setOpen(undefined)
    map?.getCanvas().focus({ preventScroll: true })
  }, [map])

  useEffect(() => {
    if (!map) return
    setRouteData(map, plan)
    if (plan) fitTrip(map, plan)
  }, [map, plan])
  useEffect(() => {
    if (map) styleRoutes(map, selected, hoveredId)
  }, [map, selected, hoveredId])
  useEffect(() => {
    if (!map || !loading || !trip) return
    map.fitBounds([[trip.origin.lon, trip.origin.lat], [trip.destination.lon, trip.destination.lat]],
      { padding: Math.min(72, map.getContainer().clientWidth / 6), maxZoom: 14, duration: 0 })
  }, [map, loading, trip])

  function hit(event: MapMouseEvent) {
    const features = event.features ?? []
    // Shared endpoints can belong to every route. Prefer the currently selected checkpoint.
    return features.find(f => f.layer?.id === checkpointLayer && f.properties?.id === selected)
      ?? features.find(f => f.layer?.id === checkpointLayer) ?? features[0]
  }

  function click(event: MapMouseEvent) {
    const feature = hit(event)
    const route = plan?.routes.find(r => r.id === feature?.properties?.id)
    if (!route || !feature || !plan) { setOpen(undefined); return }
    onSelect(route.id)
    const point = feature.layer?.id === checkpointLayer ? route.checkpoints[feature.properties!.index] : undefined
    setOpen(point ? { routeId: route.id, routeName: route.name, plan, point } : undefined)
  }

  return <section className="map-overview" aria-label="Route map">
    {token && <Map ref={ref} initialViewState={initialView} mapboxAccessToken={token}
      mapStyle="mapbox://styles/mapbox/light-v11" projection={{ name: 'mercator' }}
      interactiveLayerIds={interactiveLayers} cursor={hoveredId ? 'pointer' : 'grab'}
      onLoad={e => { installRouteLayers(e.target); setMap(e.target); setMapError(false) }}
      onError={() => { if (!map) setMapError(true) }}
      onClick={click} onMouseMove={e => {
        if (matchMedia(fineHover).matches) onHover?.(hit(e)?.properties?.id)
      }} onMouseLeave={() => onHover?.(undefined)}>
      {labels.map(label => <Marker key={label.id} longitude={label.lon} latitude={label.lat}
        style={{ pointerEvents: 'none' }}><span className="map-letter" style={{ backgroundColor: routeColor(label.id) }}>
          {label.id.toUpperCase()}
        </span></Marker>)}
      {trip && !error && [trip.origin, trip.destination].map((place, i) =>
        <Marker key={i} longitude={place.lon} latitude={place.lat} anchor="center" style={{ pointerEvents: 'none' }}>
          <span className={'endpoint endpoint-' + i}><b>{place.label.split(',')[0]}</b></span>
        </Marker>)}
      {open && <CheckpointPopup key={open.routeId + '-' + open.point.mile} point={open.point}
        routeName={open.routeName} onClose={closePopup} />}
    </Map>}
    {!error && <Legend />}
    {map && !error && <div className="map-tools">
      <button className="material-sm press" aria-label="Zoom in" onClick={() => map.zoomIn()}>+</button>
      <button className="material-sm press" aria-label="Zoom out" onClick={() => map.zoomOut()}>−</button>
      <button className="material-sm press" aria-label="Recenter on trip" onClick={() =>
        plan ? fitTrip(map, plan) : map.jumpTo({ center: [-96, 38], zoom: 3 })}>⌖</button>
    </div>}
    {!plan && !loading && !error && <div className="overview-hint material" role="status">
      <svg width="28" height="28" viewBox="0 0 28 28" fill="none" stroke="currentColor" strokeWidth="1.8" className="mx-auto mb-2 text-ocean" aria-hidden="true">
        <path d="M4 21c4-1 5-9 10-9s6 8 10 6" /><circle cx="6" cy="21" r="2" fill="currentColor" /><circle cx="22" cy="18" r="2" fill="currentColor" />
      </svg>Enter a trip to compare routes by weather risk.
    </div>}
    {plan && (!token || mapError) && <div className="overview-hint material" role="alert">
      {token ? 'The route map could not be loaded.' : 'Set VITE_MAPBOX_TOKEN to display the route map.'}
    </div>}
    {loading && <div className="map-progress" role="progressbar" aria-label="Planning routes" />}
    {!error && (loading || forecastPending) && <div className="forecast-placeholder material" role="status">
      <div className="forecast-row">
        <button type="button" disabled>◇ Layer: Risk</button>
        <button type="button" disabled aria-label="Play forecast">▶</button>
        <span>{plan ? 'Loading 48-hour forecast…' : 'Loading forecast…'}</span>
      </div>
      <div className="forecast-track" aria-hidden="true" />
    </div>}
  </section>
})
