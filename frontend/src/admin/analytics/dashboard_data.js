// 지도 연동 관제 대시보드용 데이터. 거점과 최근 7일 수치는 shared/simulation.js를 그대로 쓴다.
// 백엔드 분석 API(/api/v1/admin/analytics/*)를 연동하면 이 모듈의 반환 형태만 맞춰 교체한다.
import { facilities, getFacility } from '../shared/simulation.js'
import { summarize } from './metrics.js'

export const TREND_DAYS = 14
const SPIKE_RATIO = 1.5 // 오늘 처리량이 직전 13일 평균의 1.5배 이상이면 급증으로 본다.
const DELAY_CRITICAL = 20 // 지연율(%) 이 값 이상이면 위험

// 시뮬레이션에는 최근 7일만 있으므로 그 앞 7일은 거점 ID로 고정한 난수로 만든다. (새로고침해도 같다)
function seeded(id) {
  let h = 2166136261
  for (const c of id) h = Math.imul(h ^ c.charCodeAt(0), 16777619)
  return () => {
    h = Math.imul(h ^ (h >>> 15), 2246822507)
    h = Math.imul(h ^ (h >>> 13), 3266489909)
    h ^= h >>> 16
    return (h >>> 0) / 4294967296
  }
}

// 오늘을 기준으로 한 최근 14일 날짜 (MM-DD)
export function trendDays(today = new Date()) {
  return Array.from({ length: TREND_DAYS }, (_, i) => {
    const d = new Date(today)
    d.setDate(d.getDate() - (TREND_DAYS - 1 - i))
    return `${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  })
}

// 센터·허브·터미널은 출고량, 매장은 판매량 (simulation.js의 demand와 같은 기준)
export function volumeSeries(place) {
  const random = seeded(place.id)
  const earlier = place.demand.map(v => Math.round(v * (0.9 + random() * 0.14)))
  return [...earlier, ...place.demand]
}

// 배송이 없는 거점(매장)은 null
export function delaySeries(place) {
  if (!place.deliveries) return null
  const random = seeded(place.id + ':delay')
  const today = place.delayed * 100 / place.deliveries
  const earlier = Array.from({ length: TREND_DAYS - 1 }, () => today * 0.5 + random() * 1.4)
  return [...earlier, today].map(v => Math.round(v * 10) / 10)
}

export function detectAnomalies(place) {
  const found = []
  const demand = place.demand.at(-1)
  if (place.stock != null && place.stock < demand) {
    found.push({ level: '위험', type: '재고 부족', description: `재고 ${place.stock.toLocaleString('ko-KR')}개, 오늘 수요 ${demand.toLocaleString('ko-KR')}개` })
  }
  if (place.delayed) {
    const rate = Math.round(place.delayed * 1000 / place.deliveries) / 10
    found.push({
      level: rate >= DELAY_CRITICAL ? '위험' : '주의', type: '배송 지연',
      description: `배송 ${place.deliveries.toLocaleString('ko-KR')}건 중 ${place.delayed}건 지연 (${rate}%)`,
    })
  }
  const series = volumeSeries(place)
  const before = series.slice(0, -1)
  const average = before.reduce((a, b) => a + b, 0) / before.length
  if (average && series.at(-1) >= average * SPIKE_RATIO) {
    found.push({ level: '주의', type: '처리량 급증', description: `오늘 ${series.at(-1).toLocaleString('ko-KR')}개, 직전 평균 ${Math.round(average).toLocaleString('ko-KR')}개` })
  }
  return found
}

export const isStore = place => place.type === '오프라인 매장'

// 지도 선: 센터 간 이동과 매장 보충 경로 (분석 대상 거점끼리만)
export const links = [
  ['WH-01', 'DC-01'], ['DC-01', 'DC-02'], ['DC-01', 'DC-03'], ['DC-01', 'DC-04'], ['DC-01', 'HB-01'],
  ['HB-01', 'DC-03'], ['HB-01', 'DC-04'], ['HB-01', 'TM-01'], ['DC-01', 'ST-01'], ['DC-03', 'ST-02'],
].map(([from, to]) => ({ from, to, replenishment: to.startsWith('ST') }))

export function facilityView(place) {
  const anomalies = detectAnomalies(place)
  return {
    ...place,
    series: volumeSeries(place),
    delay: delaySeries(place),
    anomalies,
    state: anomalies.some(a => a.level === '위험') ? '위험' : anomalies.length ? '주의' : '정상',
    stats: summarize([place]),
  }
}

export function monitorData(today = new Date()) {
  const views = facilities.map(facilityView)
  const flows = views.filter(v => !isStore(v))
  const delays = views.filter(v => v.delay)
  return {
    days: trendDays(today),
    facilities: views,
    national: {
      series: flows[0].series.map((_, i) => flows.reduce((sum, v) => sum + v.series[i], 0)),
      // 거점별 지연율의 단순 평균 (일자별 배송 건수가 없어 가중 평균을 쓸 수 없다)
      delay: delays[0].delay.map((_, i) => Math.round(delays.reduce((sum, v) => sum + v.delay[i], 0) * 10 / delays.length) / 10),
      stats: summarize(facilities),
      anomalies: views.flatMap(v => v.anomalies.map(a => ({ ...a, facility: v }))),
    },
  }
}

export { getFacility }
