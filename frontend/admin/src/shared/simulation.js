// 입출고와 수요는 개수, 작업량은 인시, 배송은 건수 기준이다.
function facility(id, name, type, stock, inbound, outbound, hours, deliveries, delayed, requested, fulfilled, demand) {
  return Object.freeze({
    id, name, type, stock, inbound, outbound, hours, deliveries, delayed, requested, fulfilled,
    demand: Object.freeze(demand),
    status: stock != null && stock < demand.at(-1) ? '위험' : delayed ? '주의' : '정상',
  })
}

export const facilities = Object.freeze([
  facility('DC-01', '이천 중앙센터', '중앙 물류센터', 54200, 1200, 3100, 50, 480, 0, 800, 800, [2200,2400,2100,2900,2600,3000,3100]),
  facility('DC-02', '원주 센터', '지역 물류센터', 18300, 980, 1510, 30, 210, 4, 560, 510, [980,1120,830,1250,1370,1180,1510]),
  facility('DC-03', '광주 센터', '지역 물류센터', 26300, 880, 1940, 40, 312, 0, 650, 650, [1210,1550,1380,1650,1750,1520,1940]),
  facility('DC-04', '대구 센터', '지역 물류센터', 32100, 1530, 2240, 35, 360, 6, 740, 710, [1650,1810,1950,1700,1880,2190,2240]),
  facility('WH-01', '인천 창고', '창고', 35800, 2120, 1700, 20, 48, 0, 0, 0, [1450,1730,1630,1710,1490,1670,1700]),
  facility('HB-01', '대전 허브', '택배 허브', null, 3600, 3540, 32, 680, 0, 0, 0, [2300,2510,2240,2900,3120,3050,3540]),
  facility('TM-01', '부산 터미널', '배송 터미널', null, 1640, 1520, 27, 510, 0, 0, 0, [1200,1350,1100,1470,1380,1410,1520]),
  facility('ST-01', '강남 매장', '오프라인 매장', 120, 90, 185, 12, 0, 0, 260, 90, [110,145,130,140,159,178,185]),
  facility('ST-02', '전주 매장', '오프라인 매장', 960, 180, 146, 10, 0, 0, 180, 180, [86,95,133,105,112,145,146]),
])

export function getFacility(id) {
  return facilities.find(item => item.id === id)
}

export const format = value => value == null ? '—' : value.toLocaleString('ko-KR')
