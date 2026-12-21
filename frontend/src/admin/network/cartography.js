import { WebMercatorViewport } from '@deck.gl/core'
import korea from './korea.json' with { type: 'json' }
import roadsUrl from './roads.json?url'
import { positions, regionForFeature } from './routes'

// Terrain Tiles z9, x433–441, y196–206. Deck uses 512px tiles.
const world = new WebMercatorViewport({ width: 1, height: 1 })
export function project(point) {
  const [x, y] = world.projectFlat(point)
  return [x * 256 - 433 * 256, (512 - y) * 256 - 196 * 256]
}

export const sites = new Map(Object.entries(positions).map(([id, p]) => [id, project(p)]))
export const national = [[125.82, 33.1], [129.68, 38.72]].map(project)

function trace(path, line) {
  line.forEach((p, i) => {
    const [x,y] = project(p)
    if (i) path.lineTo(x,y)
    else path.moveTo(x,y)
  })
}

// Keep the background roads out of the initial JS bundle and retain fleet paths offline.
export async function loadHighways(signal) {
  const response = await fetch(roadsUrl, { signal })
  if (!response.ok) throw new Error('Road data unavailable')
  const roads = await response.json()
  const highways = new Path2D()
  roads.forEach(line => trace(highways, line))
  return highways
}
export const provinces = korea.features.map(f => {
  const path = new Path2D()
  const { type, coordinates } = f.geometry
  const rings = type === 'Polygon' ? coordinates : coordinates.flat()
  rings.forEach(line => {
    trace(path, line)
    path.closePath()
  })
  return { path, region: regionForFeature(f) }
})

// 경로의 누적 거리로 보간해 교차로에서 꼭짓점 수에 따라 속도가 변하지 않게 한다.
const lanes = new WeakMap()
export function laneFor(trip) {
  if (lanes.has(trip)) return lanes.get(trip)
  const path = new Path2D()
  trace(path, trip.path)
  const points = trip.path.map(project)
  const distances = [0]
  for (let i = 1; i < points.length; i++) {
    const [x, y] = points[i - 1]
    distances.push(distances[i - 1] + Math.hypot(points[i][0] - x, points[i][1] - y))
  }
  const lane = { path, points, distances, length: distances.at(-1) }
  lanes.set(trip, lane)
  return lane
}

const projected = new WeakMap()
export function siteFor(p) {
  if (p.lon == null) return sites.get(p.id)
  if (!projected.has(p)) projected.set(p, project([p.lon,p.lat]))
  return projected.get(p)
}

export function along(lane, distance) {
  const { points, distances } = lane
  let low = 0
  let high = points.length - 1
  while (high - low > 1) {
    const mid = (low + high) >> 1
    if (distances[mid] < distance) low = mid
    else high = mid
  }
  const t = (distance - distances[low]) / (distances[high] - distances[low] || 1)
  return points[low].map((v, i) => v + (points[high][i] - v) * t)
}

// Top-down truck sprite, facing east. Cargo body, cab, windscreen and rear lights.
export function truckSprite(van) {
  const sprite = document.createElement('canvas')
  sprite.width = 100
  sprite.height = 44
  const ctx = sprite.getContext('2d')
  ctx.scale(2,2)
  ctx.translate(18,11)
  const light = ctx.createLinearGradient(9,0,30,0)
  light.addColorStop(0,'#fffccc99')
  light.addColorStop(1,'#fffccc00')
  ctx.fillStyle = light
  ctx.beginPath()
  ctx.moveTo(8,-3)
  ctx.lineTo(30,-10)
  ctx.lineTo(30,10)
  ctx.lineTo(8,3)
  ctx.fill()
  const tail = van ? -7 : -11
  ctx.fillStyle = '#0a1720'
  ctx.fillRect(tail-1,-5,11-tail,11)
  ctx.fillStyle = van ? '#ff9980' : '#eef8ff'
  ctx.fillRect(tail,-4,3-tail,8)
  ctx.fillStyle = '#aab7bf'
  ctx.fillRect(tail,3,3-tail,1)
  ctx.fillStyle = van ? '#ff9068' : '#d2ff55'
  ctx.fillRect(4,-4,5,8)
  ctx.fillStyle = '#254155'
  ctx.fillRect(7,-3,1.5,6)
  for (const side of [-3,2]) {
    ctx.fillStyle = '#fff'
    ctx.fillRect(9,side,1,1.5)
    ctx.fillStyle = '#ff532f'
    ctx.fillRect(tail,side,1,1.5)
  }
  return sprite
}
