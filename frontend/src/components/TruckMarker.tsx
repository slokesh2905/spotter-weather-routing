import { memo, type RefObject } from 'react'
import { Marker } from 'react-map-gl'
import type { Marker as MapboxMarker } from 'mapbox-gl'
import type { RouteResult } from '../api/types'
import { formatEta } from '../lib/risk'

export const TruckMarker = memo(function TruckMarker({ route, marker, tag }: {
  route: RouteResult; marker: RefObject<MapboxMarker>; tag: RefObject<HTMLSpanElement>
}) {
  const [lon, lat] = route.geometry.coordinates[0]
  return <Marker ref={marker} longitude={lon} latitude={lat} style={{ pointerEvents: 'none' }}>
    <div className="forecast-truck" role="img" aria-label={'Truck on ' + route.name}>
      <svg width="21" height="21" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" aria-hidden="true">
        <path d="M2 5.5h8.5v7H2zM10.5 8h3.3l2.2 2.6v1.9h-5.5z" />
        <circle cx="5.5" cy="13.5" r="1.4" /><circle cx="13.5" cy="13.5" r="1.4" />
      </svg>
      <span ref={tag} className="arrival-tag material-sm" hidden>Arrived {formatEta(route.arrival)}</span>
    </div>
  </Marker>
})
