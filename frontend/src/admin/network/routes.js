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
  return { ...record, id, name, type }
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
