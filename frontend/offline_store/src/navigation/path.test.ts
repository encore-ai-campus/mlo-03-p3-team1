import { expect, test } from 'vitest'
import { depth, displays, distanceTo, obstacles, viewingSpot, width } from '../layout'
import { path, type Point } from './path'

const door = { x: 0.55, z: 5.57 }
const exit = { x: -0.55, z: 5.57 }
const queue = [
  { x: -4.45, z: 3 },
  { x: -4.45, z: 4 },
  { x: -4.45, z: 5 },
  { x: -3.55, z: 5.34 },
]
const stops: Point[] = [door, ...displays.map(viewingSpot), ...queue, exit]

test('all shopping stops connect without taking shortcuts through a shelf or wall', () => {
  for (const start of stops) {
    for (const end of stops) {
      if (start === end) continue
      const steps = path(start, end)
      expect(steps.at(-1)).toMatchObject({ x: end.x, z: end.z })
      expect(steps[0]).not.toMatchObject({ x: start.x, z: start.z })
      let previous = start
      let clearance = Infinity
      for (const p of steps) {
        const dx = p.x - previous.x
        const dz = p.z - previous.z
        const count = Math.ceil(Math.hypot(dx, dz) / 0.03)
        for (let i = 1; i <= count; i++) {
          const point = { x: previous.x + (dx * i) / count, z: previous.z + (dz * i) / count }
          clearance = Math.min(clearance, width / 2 - Math.abs(point.x), depth / 2 - Math.abs(point.z))
          for (const fixture of obstacles) clearance = Math.min(clearance, distanceTo(point, fixture))
        }
        previous = p
      }
      expect(clearance).toBeGreaterThanOrEqual(0.33 - 1e-8)
    }
  }
})

test('customers advance straight between waiting positions and stop at the destination', () => {
  expect(path(queue[1], queue[0])).toEqual([queue[0]])
  expect(path(door, door)).toEqual([])
})

test('a destination inside a display or too close to a wall is unreachable', () => {
  expect(path(door, displays[0])).toEqual([])
  expect(path(door, { x: 1, z: depth / 2 - 0.2 })).toEqual([])
})
