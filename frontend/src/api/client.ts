import type { HeatmapRequest, HeatmapResponse, PlanRequest, PlanResponse } from './types'

const base = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/+$/, '')

export class ApiError extends Error {
  readonly status: number
  readonly detail: string

  constructor(status: number, detail: string) {
    super(detail)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

function errorDetail(value: unknown): string {
  if (typeof value === 'string') return value
  if (Array.isArray(value)) return value.map(errorDetail).join(' ')
  if (value && typeof value === 'object') {
    if ('detail' in value) return errorDetail(value.detail)
    return Object.entries(value).map(([field, issue]) => `${field}: ${errorDetail(issue)}`).join(' ')
  }
  return ''
}

async function request<T>(path: string, body?: HeatmapRequest): Promise<T> {
  const response = await fetch(`${base}/api/${path}`, body && {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null)
    throw new ApiError(response.status, errorDetail(payload) || response.statusText || `HTTP ${response.status}`)
  }
  return response.json()
}

export function postPlan(r: PlanRequest): Promise<PlanResponse> {
  return request('plan', r)
}

export function postHeatmap(r: HeatmapRequest): Promise<HeatmapResponse> {
  return request('heatmap', r)
}

export async function pingHealth(): Promise<void> {
  await request('health')
}
