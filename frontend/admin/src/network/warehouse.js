import { adminRequest } from '../shared/admin_api.js'
import { getFacility } from '../shared/simulation.js'
import { places, regionOf, regions, routes } from './routes.js'

const previous = new Map(places.map(p => [p.id,p]))
const base = '/api/v1/admin/warehouses'

export const request = (path, signal) => adminRequest(base + path, undefined, signal)
export const productTotals = ids => request('/products/totals?ids=' + ids.join(','))
export const manageLotStock = body => adminRequest('/api/v1/admin/inventory/lot-operations', body)
export const integratedStock = (path, params, signal) => adminRequest(
  `/api/v1/admin/inventory/integrated-stock/${path}?${new URLSearchParams(params)}`, undefined, signal,
)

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
