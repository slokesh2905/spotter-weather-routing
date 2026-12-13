export type LevelName = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel' | 'unknown'
export type LonLat = [number, number]
export type HeatLayer = 'risk' | 'wind' | 'rain' | 'snow'

export interface Place {
  lat: number
  lon: number
  label: string
}

export interface HeatmapRequest {
  origin: Place
  destination: Place
  departure: string
  load_lb: number
}

export interface PlanRequest extends HeatmapRequest {
  interval_mi: 10 | 25 | 50
}

export interface Checkpoint {
  mile: number
  lon: number
  lat: number
  eta: string
  wind_mph: number | null
  gust_mph: number | null
  rain_in: number | null
  snow_in: number | null
  level: LevelName
  reasons: string[]
}

export interface RouteResult {
  id: string
  name: string
  rank: number
  recommended: boolean
  source: 'mapbox' | 'detour'
  distance_mi: number
  duration_s: number
  arrival: string
  geometry: { type: 'LineString'; coordinates: LonLat[] }
  timeline: number[]
  summary: {
    miles_by_level: Record<LevelName, number>
    avg_risk: number | null
    has_no_travel: boolean
  }
  checkpoints: Checkpoint[]
}

export interface PlanResponse {
  routes: RouteResult[]
  recommendation: { route_id: string; reason: string }
  warnings: string[]
}

export interface HeatmapResponse {
  hours: string[]
  points: LonLat[]
  risk: (0 | 1 | 2 | 3 | 4 | null)[][]
  wind: (number | null)[][]
  rain: (number | null)[][]
  snow: (number | null)[][]
}
