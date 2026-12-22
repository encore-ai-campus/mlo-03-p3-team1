import { getFacility } from '../shared/simulation.js'
import data from './network.json' with { type: 'json' }

export const regions = [
  { name: '수도권', codes: [11, 28, 41] },
  { name: '강원권', codes: [42] },
  { name: '호남권', codes: [29, 45, 46] },
  { name: '영남권', codes: [26, 27, 31, 47, 48] },
  { name: '충청권', codes: [30, 43, 44, 50] },
  { name: '제주권', codes: [49] },
].map((region, i) => ({ ...region, hub: 'DC-0' + (i + 1), ids: [] }))

export const positions = {}
const membership = new Map()
export const regionOf = id => membership.get(id)
export const regionForFeature = f => regions.find(r => r.codes.includes(Number(f.properties.shapeISO.slice(3))))

// 기존 실적에만 연결하는 모의 수용량, 다음 입고량, 예정일(오늘 기준), 출고 대기량.
const plans = {
  'DC-01': [80000, 2300, 1, 720],
  'DC-02': [30000, 1200, 2, 310],
  'DC-03': [28000, 500, 3, 860],
  'DC-04': [48000, 1600, 1, 640],
  'WH-01': [50000, 2300, 1, 420],
  'HB-01': [null, 1800, 1, 60],
  'TM-01': [null, 920, 1, 120],
  'ST-01': [1200, 400, 1, 0],
  'ST-02': [1000, 0, null, 0],
}

// 실적이 없는 모의 거점은 임의 재고나 정상 판정을 표시하지 않는다.
export const places = data.places.map(([area, id, name, lon, lat]) => {
  const region = regions[area - 1]
  region.ids.push(id)
  membership.set(id, region)
  positions[id] = [lon, lat]
  const record = getFacility(id)
  const type = id.startsWith('DC') ? '중앙 물류센터'
    : id.startsWith('ST') ? '오프라인 매장'
    : id === 'WH-01' ? '지역 물류센터' : record?.type ?? '지역 물류센터'
  const [capacity, expected, days, pending] = plans[id] ?? []
  const utilization = capacity && record?.stock != null ? 100 * record.stock / capacity : null
  const status = !record ? '미집계' : record.status === '위험' ? '재고 부족'
    : utilization >= 90 ? '재고 과잉' : record.delayed ? '배송 지연' : '정상'
  return { ...record, id, name, type, capacity, expected, days, pending, utilization, status }
})

const index = new Map(places.map(p => [p.id, p]))
export const findPlace = id => index.get(id)
export const placesIn = region => region ? region.ids.map(findPlace) : regions.map(r => findPlace(r.hub))
export const routes = data.paths.map(([from, to, path], i) => ({
  from: findPlace(from), to: findPlace(to), path,
  label: to.startsWith('ST') ? '매장 배송' : '간선 운송',
  vehicle: 'TR-' + (101 + i),
}))

export const routesIn = region => routes.filter(t => !region ||
  (regionOf(t.from.id) === region && regionOf(t.to.id) === region))

export function filterPlaces(items, type, status, search = '') {
  const term = search.trim().toUpperCase()
  return items.filter(p => (!type || p.type === type) && (!status || p.status === status) &&
    (p.name.toUpperCase().includes(term) || p.id.includes(term)))
}

export function direction(trip, selected) {
  if (trip.to.id === selected?.id) return '입고'
  if (trip.from.id === selected?.id) return '출고'
  return trip.label === '매장 배송' ? '출고' : '입고'
}
