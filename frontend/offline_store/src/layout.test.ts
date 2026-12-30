import { expect, test } from 'vitest'
import { depth, displays, distanceTo, entrance, nearestDisplay, obstacles, viewingSpot, width } from './layout'

test.each(displays)('visiting $code reaches its own aisle without clipping into another fixture', (display) => {
  const spot = viewingSpot(display)
  expect(nearestDisplay(spot)).toBe(display)
  expect(Math.abs(spot.x)).toBeLessThan(width / 2 - 0.29)
  expect(Math.abs(spot.z)).toBeLessThan(depth / 2 - 0.29)
  for (const object of obstacles) expect(distanceTo(spot, object)).toBeGreaterThan(0.29)
})

test('the entrance is clear and all shelf addresses are unique', () => {
  expect(nearestDisplay(entrance)).toBeUndefined()
  expect(new Set(displays.map((d) => d.code)).size).toBe(displays.length)
})
