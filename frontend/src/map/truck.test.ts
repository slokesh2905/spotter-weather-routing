import { expect, it } from 'vitest'
import type { LonLat } from '../api/types'
import { positionAtOffset } from './truck'

const coords: LonLat[] = [[-100, 40], [-99, 42], [-97, 44]]
it.each([
  [-60, coords[0], false], [20, [-99.5, 41], false], [70, [-98, 43], false],
  [100, coords[2], true], [120, coords[2], true],
] as const)('locates the truck at %s seconds', (time, pos, arrived) => {
  expect(positionAtOffset(coords, [0, 40, 100], time)).toEqual({ pos, arrived })
})
