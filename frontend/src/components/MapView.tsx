import { forwardRef, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import Map, { Marker, type MapMouseEvent, type MapRef } from 'react-map-gl'
import type { Map as MapboxMap, Marker as MapboxMarker } from 'mapbox-gl'
import 'mapbox-gl/dist/mapbox-gl.css'
import type { Checkpoint, HeatLayer, HeatmapResponse, Place, PlanResponse } from '../api/types'
import { checkpointLayer, fineHover, fitTrip, installRouteLayers, routeColor, routeLayer, selectedLayer, setRouteData, styleRoutes } from '../map/routeLayers'
import { CheckpointPopup } from './CheckpointPopup'
import { Legend } from './Legend'
import { HeatmapControls } from './HeatmapControls'
import { TruckMarker } from './TruckMarker'
import { ForecastLayers } from '../map/forecastLayers'
import { positionAtOffset } from '../map/truck'

interface Props {
  plan?: PlanResponse
  selectedId?: string
  onSelect(id: string): void
  heatmap?: HeatmapResponse
  heatLayer: HeatLayer
  onLayer(layer: HeatLayer): void
  hoveredId?: string
  onHover?(id?: string): void
  trip?: { origin: Place; destination: Place; departure: string }
  loading?: boolean
  error?: boolean
  forecastPending?: boolean
}

const token = import.meta.env.VITE_MAPBOX_TOKEN
const interactiveLayers = [routeLayer, selectedLayer, checkpointLayer]
const initialView = { longitude: -96, latitude: 38, zoom: 3 }

export const MapView = forwardRef<MapRef, Props>(function MapView({
  plan, selectedId, hoveredId, onSelect, onHover, loading, error, forecastPending, trip, heatmap, heatLayer, onLayer,
}, ref) {
  const [map, setMap] = useState<MapboxMap>()
  const [mapError, setMapError] = useState(false)
  const [open, setOpen] = useState<{ plan: PlanResponse; routeId: string; routeName: string; point: Checkpoint }>()
  const selected = selectedId ?? plan?.recommendation.route_id
  const route = plan?.routes.find(r => r.id === selected)
  const forecast = error ? undefined : heatmap
  const start = Date.parse(forecast?.hours[0] ?? '')
  const departure = Date.parse(trip?.departure ?? '')
  const hour = useRef(0)
  const heat = useRef<ForecastLayers>()
  const truck = useRef<MapboxMarker>(null)
  const arrivalTag = useRef<HTMLSpanElement>(null)
  const moveTruck = useCallback((h: number) => {
    if (!route || !truck.current || !Number.isFinite(start)) return
    const { pos, arrived } = positionAtOffset(route.geometry.coordinates, route.timeline, h * 3600 - (departure - start) / 1000)
    const current = truck.current.getLngLat()
    if (current.lng !== pos[0] || current.lat !== pos[1]) truck.current.setLngLat(pos)
    if (arrivalTag.current) arrivalTag.current.hidden = !arrived
  }, [route, departure, start])
  const renderHour = useCallback((h: number) => {
    heat.current?.paint(h)
    moveTruck(h)
  }, [moveTruck])
  useLayoutEffect(() => {
    if (!forecast) hour.current = 0
    heat.current?.setData(forecast)
    if (forecast) heat.current?.paint(hour.current)
  }, [map, forecast])
  useLayoutEffect(() => { heat.current?.select(heatLayer, hour.current) }, [map, heatLayer])
  useLayoutEffect(() => { moveTruck(hour.current) }, [map, moveTruck])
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
    if (!plan) return
    fitTrip(map, plan)
    const mobile = matchMedia('(max-width: 640px)')
    const refit = () => { map.resize(); fitTrip(map, plan) }
    mobile.addEventListener('change', refit)
    return () => mobile.removeEventListener('change', refit)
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
      ?? features.find(f => f.layer?.id === checkpointLayer) ?? features.at(0)
  }

  function click(event: MapMouseEvent) {
    let feature = hit(event)
    if (map && plan && matchMedia('(pointer: coarse)').matches && feature?.layer?.id !== checkpointLayer) {
      // Keep dots small on the map while giving each checkpoint a 44px touch target.
      const { x, y } = event.point
      const nearby = map.queryRenderedFeatures([[x - 22, y - 22], [x + 22, y + 22]], { layers: interactiveLayers })
      let closest = Infinity
      for (const candidate of nearby) {
        if (candidate.layer?.id !== checkpointLayer || candidate.geometry.type !== 'Point') continue
        const [lng, lat] = candidate.geometry.coordinates
        const pixel = map.project([lng, lat])
        const distance = Math.hypot(pixel.x - x, pixel.y - y)
        if (distance <= 22 && (distance < closest || (distance === closest && candidate.properties?.id === selected))) {
          closest = distance
          feature = candidate
        }
      }
      feature ??= nearby.find(f => f.layer?.id === selectedLayer || f.layer?.id === routeLayer)
    }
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
      onLoad={e => {
        installRouteLayers(e.target)
        heat.current = new ForecastLayers(e.target)
        setMap(e.target)
        setMapError(false)
      }}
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
      {route && <TruckMarker route={route} marker={truck} tag={arrivalTag} />}
      {open && <CheckpointPopup key={open.routeId + '-' + open.point.mile} point={open.point}
        routeName={open.routeName} onClose={closePopup} />}
    </Map>}
    {!error && <Legend layer={heatLayer} />}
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
    {route && trip && forecast && Number.isFinite(start) && <HeatmapControls hours={forecast.hours} start={start}
      route={route} destination={trip.destination.label.split(',')[0]} hour={hour} onFrame={renderHour} layer={heatLayer} onLayer={onLayer} />}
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
