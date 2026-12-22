// 분석 대시보드의 SVG 지도. 경계와 거점 좌표는 전국 물류 네트워크 화면과 같은 데이터를 쓴다.
import korea from '../network/korea.json' with { type: 'json' }
import { positions, regionForFeature, regions } from '../network/routes.js'

const WEST = 125.75
const NORTH = 38.7
const KX = 100 * Math.cos(36 * Math.PI / 180) // 위도 36도 기준으로 경도 간격을 줄여 남북으로 늘어나지 않게 한다.
const KY = 100

export const view = { width: Math.round((129.65 - WEST) * KX), height: Math.round((NORTH - 33.05) * KY) }

export const project = ([lon, lat]) => [(lon - WEST) * KX, (NORTH - lat) * KY]
const round = v => Math.round(v * 10) / 10

function ringPath(ring) {
  let d = ''
  let last
  for (const point of ring) {
    const [x, y] = project(point)
    // 0.5px보다 가까운 점은 생략해 SVG 경로 크기를 줄인다.
    if (last && Math.hypot(x - last[0], y - last[1]) < 0.5) continue
    d += (d ? 'L' : 'M') + round(x) + ' ' + round(y)
    last = [x, y]
  }
  return d + 'Z'
}

const centers = new Map(regions.map(r => [r.name, { x: 0, y: 0, n: 0 }]))

export const provinces = korea.features.map(feature => {
  const { type, coordinates } = feature.geometry
  const rings = type === 'Polygon' ? coordinates : coordinates.flat()
  const region = regionForFeature(feature)
  const center = centers.get(region.name)
  for (const [x, y] of rings[0].map(project)) {
    center.x += x
    center.y += y
    center.n += 1
  }
  return { region: region.name, d: rings.map(ringPath).join('') }
})

// 권역 중심점 (권역에 속한 시도 경계 꼭짓점의 평균)
export const regionCenters = Object.fromEntries([...centers].map(([name, c]) => [name, [round(c.x / c.n), round(c.y / c.n)]]))

export const sitePoint = id => positions[id] && project(positions[id])
