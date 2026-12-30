import { depth, obstacles, width } from '../layout'

export type Point = { x: number; z: number }
const radius = 0.33
const shelves = obstacles.map(({ x, z, w, d }) => ({ x, z, rx: w / 2 + radius, rz: d / 2 + radius }))

function walkable(p: Point) {
  return (
    Math.abs(p.x) <= width / 2 - radius &&
    Math.abs(p.z) <= depth / 2 - radius &&
    !shelves.some((s) => Math.abs(p.x - s.x) < s.rx && Math.abs(p.z - s.z) < s.rz)
  )
}

function clear(a: Point, b: Point) {
  const dx = b.x - a.x
  const dz = b.z - a.z
  // A segment misses a padded rectangle if their projections separate on x, z or the segment normal.
  return !shelves.some(({ x, z, rx, rz }) => {
    if (x + rx < Math.min(a.x, b.x) || x - rx > Math.max(a.x, b.x)) return false
    if (z + rz < Math.min(a.z, b.z) || z - rz > Math.max(a.z, b.z)) return false
    return Math.abs((x - a.x) * dz - (z - a.z) * dx) <= rx * Math.abs(dz) + rz * Math.abs(dx)
  })
}

function distance(a: Point, b: Point) {
  return Math.hypot(a.x - b.x, a.z - b.z)
}

// Static visibility graph. Leave a little extra space at turns to avoid grazing shelf ends.
const corners = shelves.flatMap(({ x, z, rx, rz }) =>
  [-1, 1].flatMap((sx) =>
    [-1, 1].map((sz) => ({ x: x + sx * (rx + 0.04), z: z + sz * (rz + 0.04) })),
  ),
).filter(walkable)
const links = corners.map((p, i) =>
  corners.flatMap((q, j) => (i !== j && clear(p, q) ? [{ index: j, length: distance(p, q) }] : [])),
)

export function path(from: Point, to: Point): Point[] {
  if (!walkable(from) || !walkable(to) || distance(from, to) === 0) return []
  const destination = { x: to.x, z: to.z }
  if (clear(from, to)) return [destination]

  const costs = corners.map((point) => (clear(from, point) ? distance(from, point) : Infinity))
  const previous = corners.map(() => -1)
  const visited = corners.map(() => false)
  let best = Infinity
  let last = -1
  while (true) {
    let current = -1
    for (let i = 0; i < costs.length; i++) {
      if (!visited[i] && costs[i] < (current < 0 ? best : costs[current])) current = i
    }
    if (current < 0) break
    visited[current] = true
    const point = corners[current]
    const total = costs[current] + distance(point, to)
    if (total >= best) continue
    if (clear(point, to)) {
      best = total
      last = current
      continue
    }
    for (const { index, length } of links[current]) {
      const cost = costs[current] + length
      if (cost < costs[index]) {
        costs[index] = cost
        previous[index] = current
      }
    }
  }
  if (last < 0) return []
  const steps = [destination]
  for (let i = last; i >= 0; i = previous[i]) steps.push({ ...corners[i] })
  return steps.reverse()
}
