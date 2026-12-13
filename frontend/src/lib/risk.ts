import type { LevelName } from '../api/types'

// Mapbox paint expressions require literal colors. Keep these in sync with tokens.css.
export const LEVEL_COLORS: Record<LevelName, string> = {
  low: '#22C55E', moderate: '#EAB308', high: '#F97316',
  severe: '#DC2626', no_travel: '#7E22CE', unknown: '#9CA3AF',
}

export const LEVEL_LABELS: Record<LevelName, string> = {
  low: 'Low', moderate: 'Moderate', high: 'High',
  severe: 'Severe', no_travel: 'No Travel', unknown: 'Unknown',
}

export function formatDuration(s: number): string {
  const minutes = Math.ceil(s / 60)
  return `${Math.floor(minutes / 60)}h ${String(minutes % 60).padStart(2, '0')}m`
}

const localEta = new Intl.DateTimeFormat(undefined, {
  weekday: 'short', hour: 'numeric', minute: '2-digit', timeZoneName: 'short',
})

export function formatEta(iso: string): string {
  return localEta.format(new Date(iso))
}

export function formatElapsed(start: number, minutes: number): string {
  const offset = '+' + Math.floor(minutes / 60) + 'h ' + String(minutes % 60).padStart(2, '0') + 'm'
  return offset + ' · ' + localEta.format(start + minutes * 60000)
}
