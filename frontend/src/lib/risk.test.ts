import { expect, it } from 'vitest'
import { formatDuration } from './risk'

it.each([
  [50700, '14h 05m'],
  [59, '0h 01m'],
])('formats %i seconds as %s', (seconds, expected) => {
  expect(formatDuration(seconds)).toBe(expected)
})
