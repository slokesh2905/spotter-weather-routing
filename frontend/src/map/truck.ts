import type { LonLat } from '../api/types'

export function positionAtOffset(coords: LonLat[], timeline: number[], offsetS: number): { pos: LonLat; arrived: boolean } {
  const last = timeline.length - 1
  if (offsetS < 0) return { pos: coords[0], arrived: false }
  if (offsetS >= timeline[last]) return { pos: coords[last], arrived: true }
  // Find the first vertex strictly after the truck, including repeated timestamps at stops.
  let left = 0, right = last
  while (right - left > 1) {
    const mid = (left + right) >>> 1
    if (timeline[mid] <= offsetS) left = mid
    else right = mid
  }
  const f = (offsetS - timeline[left]) / (timeline[right] - timeline[left])
  const [x, y] = coords[left], [nextX, nextY] = coords[right]
  return { pos: [x + (nextX - x) * f, y + (nextY - y) * f], arrived: false }
}
