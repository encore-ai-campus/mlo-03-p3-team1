import { facilities } from '../shared/simulation.js'

// 분석 화면과의 링크를 유지하기 위해 기존 거점 ID를 그대로 쓴다.
export const regions = [
  { name: '수도권', codes: [11, 28, 41], center: [126.93, 37.68], ids: ['DC-01', 'WH-01', 'ST-01'] },
  { name: '강원권', codes: [42], center: [128.35, 37.83], ids: ['DC-02', 'ST-03'] },
  { name: '충청권', codes: [30, 43, 44, 50], center: [127.27, 36.57], ids: ['DC-05', 'HB-01'] },
  { name: '호남권', codes: [29, 45, 46], center: [126.98, 35.27], ids: ['DC-03', 'ST-02'] },
  { name: '영남권', codes: [26, 27, 31, 47, 48], center: [128.75, 35.97], ids: ['DC-04', 'TM-01'] },
  { name: '제주권', codes: [49], center: [126.55, 33.38], ids: ['DC-06', 'ST-04'] },
]

export const positions = {
  'DC-01': [127.44, 37.26], 'WH-01': [126.66, 37.45], 'ST-01': [127.05, 37.51],
  'DC-02': [127.94, 37.34], 'ST-03': [128.87, 37.75],
  'DC-05': [127.14, 36.82], 'HB-01': [127.38, 36.35],
  'DC-03': [126.86, 35.17], 'ST-02': [127.15, 35.82],
  'DC-04': [128.58, 35.87], 'TM-01': [129.04, 35.15],
  'DC-06': [126.49, 33.49], 'ST-04': [126.56, 33.25],
}

// 공통 데이터가 없는 권역의 예시는 네트워크 안에서만 사용한다.
export const places = [
  ...facilities.map(p => p.id === 'WH-01' ? { ...p, name: '인천 센터', type: '지역 물류센터' } : p),
  { id: 'ST-03', name: '강릉 매장', type: '오프라인 매장', stock: 650, inbound: 130, outbound: 98 },
  { id: 'DC-05', name: '천안 센터', type: '지역 물류센터', stock: 18200, inbound: 920, outbound: 1250 },
  { id: 'DC-06', name: '제주 센터', type: '지역 물류센터', stock: 9400, inbound: 640, outbound: 810 },
  { id: 'ST-04', name: '서귀포 매장', type: '오프라인 매장', stock: 720, inbound: 200, outbound: 140 },
].map(p => ({ status: '정상', ...p }))

export const central = places.find(p => p.id === 'DC-01')
export const regionOf = id => regions.find(r => r.ids.includes(id))
export const regionForFeature = f => regions.find(r => r.codes.includes(Number(f.properties.shapeISO.slice(3))))
export const placesIn = region => region ? places.filter(p => region.ids.includes(p.id)) : [central]

export const routes = [
  ['DC-01','WH-01','재고 이동'],
  ['DC-01','DC-02','재고 이동'],
  ['DC-01','DC-03','재고 이동'],
  ['DC-01','DC-04','재고 이동'],
  ['DC-01','ST-01','매장 보충'],
  ['DC-02','ST-01','매장 보충'],
  ['DC-03','ST-02','매장 보충'],
  ['DC-01','HB-01','온라인 출고'],
  ['DC-04','HB-01','온라인 출고'],
  ['HB-01','TM-01','지역별 분류 및 이동'],
  ['DC-02','ST-03','매장 보충'],
  ['DC-05','HB-01','온라인 출고'],
  ['DC-04','TM-01','지역 배송'],
  ['DC-06','ST-04','매장 보충'],
  ['DC-01','DC-05','재고 이동'],
  ['DC-01','DC-06','재고 이동'],
].map(([from, to, label], index) => ({
  from: places.find(p => p.id === from),
  to: places.find(p => p.id === to),
  label, vehicle: 'TR-' + (101 + index),
}))
