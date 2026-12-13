import { describe, expect, it } from 'vitest'
import type { HeatmapResponse } from '../api/types'
import { toHeatmapGeoJSON, weightExpression } from './heatmap'

it('flattens all 49 frames per point, preserving zero and marking missing readings', () => {
  const rows = () => [Array(49).fill(0), Array(49).fill(null)]
  const h: HeatmapResponse = { hours: [], points: [[-90, 40], [-89, 41]], risk: rows(), wind: rows(), rain: rows(), snow: rows() }
  h.risk[0][48] = 4
  h.wind[1][6] = 26
  const { features } = toHeatmapGeoJSON(h)
  expect(features.map(p => p.geometry.coordinates)).toEqual(h.points)
  expect(features[0].properties).toMatchObject({ risk_0: 0, risk_48: 4, snow_48: 0 })
  expect(features[1].properties).toMatchObject({ risk_48: -1, wind_6: 26, rain_0: -1 })
})
describe('normalized wind weights', () => {
  it('reads just frame 6 at 6.0', () => {
    expect(weightExpression('wind', 6.0)).toEqual(['max', 0, ['/', ['get', 'wind_6'], 60]])
  })
  it('blends frames 6 and 7 at 6.25', () => {
    expect(weightExpression('wind', 6.25)).toEqual(['max', 0, ['/', ['+',
      ['*', 0.75, ['get', 'wind_6']], ['*', 0.25, ['get', 'wind_7']]], 60]])
  })
  it('never reads beyond frame 48', () => {
    expect(weightExpression('risk', 48)).toEqual(['max', 0, ['/', ['get', 'risk_48'], 4]])
  })
})
