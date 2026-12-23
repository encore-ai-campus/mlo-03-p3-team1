import { getFacility } from '../shared/simulation.js'
import { places, regionOf, regions, routes } from './routes.js'

const previous = new Map(places.map(p => [p.id,p]))
const base = '/api/v1/admin/warehouses'

export async function request(path, key, signal) {
  const response = await fetch(base + path, {
    headers: key ? { Authorization: 'Bearer ' + key } : {},
    cache: 'no-store', signal, redirect: 'error',
  })
  if (response.status === 401) throw new Error('관리자 조회 키를 확인하세요.')
  if (!response.ok) throw new Error('재고 API에 연결할 수 없습니다.')
  const body = await response.json()
  if (!body.success || !body.data) throw new Error('조회 결과를 확인할 수 없습니다.')
  return body.data
}

export const areaOf = p => p?.area ? regions[p.area - 1] : regionOf(p?.id)

export function networkData(rows) {
  const all = rows ? rows.map(row => {
    const prior = previous.get(row.id)
    // 실제 상품 수량은 인증된 응답에만 있다. 이전 시연 수량으로 대체하지 않는다.
    const utilization = row.capacity ? 100 * row.stock / row.capacity : null
    const { inbound, outbound } = getFacility(row.id) ?? {}
    return { inbound, outbound, days: prior?.days, expected: prior?.expected,
      pending: prior?.pending, ...row, utilization }
  }) : places
  const index = new Map(all.map(p => [p.id, p]))
  if (regions.some(r => !index.has(r.hub))) throw new Error('권역별 중앙센터 정보가 없습니다.')
  // 주행 시연용 기존 도로의 끝점을 같은 권역에서 가장 가까운 실제 매장으로 연결한다.
  const fleet = rows ? routes.flatMap(t => {
    const from = index.get(t.from.id)
    let to = index.get(t.to.id)
    if (!to && t.to.id.startsWith('ST')) {
      const [lon, lat] = t.path.at(-1)
      let best = Infinity
      for (const p of all) {
        if (!p.id.startsWith('ST') || areaOf(p) !== regionOf(t.to.id)) continue
        const distance = ((p.lon-lon)*.8)**2 + (p.lat-lat)**2
        if (distance < best) { best = distance; to = p }
      }
    }
    if (!from || !to) return []
    return [{ ...t, from, to, path: [[from.lon,from.lat], ...t.path.slice(1,-1), [to.lon,to.lat]] }]
  }) : routes
  return { all, index, fleet }
}

export function filterByProduct(rows, quantities) {
  if (!quantities) return rows
  return rows.filter(p => quantities.has(p.id))
    .sort((a,b) => quantities.get(b.id) - quantities.get(a.id))
}

export const palette = {
  '정상': '#50df00', '재고 부족': '#ff7878', '재고 과잉': '#ffca58',
  '배송 지연': '#be9aff', '미집계': '#adbdca',
}

export function regionalStock(places) {
  const summaries = new Map()
  for (const place of places) {
    const hub = areaOf(place)?.hub
    if (!hub) continue
    if (!summaries.has(hub)) {
      summaries.set(hub, { total: 0, counts: Object.fromEntries(Object.keys(palette).map(key => [key, 0])) })
    }
    const summary = summaries.get(hub)
    summary.total++
    summary.counts[Object.hasOwn(palette, place.status) ? place.status : '미집계']++
  }
  return summaries
}
