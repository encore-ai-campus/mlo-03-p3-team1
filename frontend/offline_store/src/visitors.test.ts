import { expect, test } from 'vitest'
import { displays, distanceTo, obstacles } from './layout'
import { sceneDimensions, visitorLimit } from './store_scene'
import { Visitors } from './visitors'

test('the three sizes have different floor dimensions', () => {
  const sizes = ['small', 'medium', 'large'] as const
  expect(sizes.map(sceneDimensions)).toEqual(['16 × 12m', '20 × 15m', '24 × 18m'])
})

test('zero to twenty visitors wander without mutating any sale or example shelf stock', () => {
  const products = displays.flatMap(display => display.items)
  const counts = products.map(product => [product.count, product.reserved])
  const visitors = new Visitors(visitorLimit, () => 0.37)
  const starting = visitors.people.map(({ x, z }) => ({ x, z }))
  for (let frame = 0; frame < 400; frame++) visitors.tick(0.08)
  expect(new Visitors(0).people).toHaveLength(0)
  expect(visitors.people).toHaveLength(visitorLimit)
  expect(visitors.people.map(({ x, z }) => ({ x, z }))).not.toEqual(starting)
  for (const visitor of visitors.people) {
    expect(obstacles.every(object => distanceTo(visitor, object) >= 0.32)).toBe(true)
  }
  expect(products.map(product => [product.count, product.reserved])).toEqual(counts)
})
