import { expect, test } from 'vitest'
import { move } from './motion'

const shelf = { x: 0, z: 0, w: 1, d: 3 }

test('stops at the nearest display even on a long frame and can back away', () => {
  const p = { x: -3, z: 0 }
  move(p, 8, 0, [shelf, { ...shelf, x: -1.5, w: 0.1 }], 12, 10)
  expect(p.x).toBeCloseTo(-1.84)
  move(p, -1, 0, [shelf, { ...shelf, x: -1.5, w: 0.1 }], 12, 10)
  expect(p.x).toBeCloseTo(-2.84)
})

test('slides along a shelf and can turn around its end', () => {
  const p = { x: 1, z: -1 }
  move(p, -2, 2, [shelf], 10, 10)
  expect(p.x).toBeCloseTo(0.79)
  expect(p.z).toBeCloseTo(1)
  move(p, 0, 1, [shelf], 10, 10)
  move(p, -2, 0, [shelf], 10, 10)
  expect(p.x).toBeCloseTo(-1.21)
})

test('a diagonal step cannot skip the corner of an endcap', () => {
  const p = { x: -3, z: -3 }
  move(p, 3.5, 3.5, [shelf], 10, 10)
  expect(p.x).toBeCloseTo(-0.79)
  expect(p.z).toBeCloseTo(0.5)
})

test('leaves room for the player on both axes at the store perimeter', () => {
  const p = { x: 0, z: 0 }
  move(p, -6, 7, [], 8, 12)
  expect(p.x).toBeCloseTo(-3.71)
  expect(p.z).toBeCloseTo(5.71)
})
