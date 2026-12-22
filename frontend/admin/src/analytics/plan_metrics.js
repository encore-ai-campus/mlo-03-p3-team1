// 운영 계획 그리드 대시보드의 계산. 그리드 값이 바뀔 때마다 차트 A~F가 이 결과로 다시 그려진다.
import { regions } from '../network/routes.js'

export const regionNames = regions.map(r => r.name)
export const BUDGET = 250_000_000 // 시연용 물류비 예산 (원)
export const LIMITS = {
  target: [0, 100_000], // 목표 처리량 (개)
  cost: [0, 10_000], // 개당 물류비 (원)
  score: [1, 5], // 서비스 평가 (점)
}
export const regionColors = {
  수도권: '#235cda', 강원권: '#119a86', 충청권: '#7a52c7', 호남권: '#e08a1e', 영남권: '#d4537e', 제주권: '#4d6382',
}

export const initialPlan = () => [
  { name: '이천 중앙센터', region: '수도권', start: '2027-01-04', end: '2027-02-12', target: 48000, cost: 1200, score: 4 },
  { name: '대전 허브', region: '충청권', start: '2027-01-18', end: '2027-03-31', target: 62000, cost: 900, score: 5 },
  { name: '대구 센터', region: '영남권', start: '2027-02-01', end: '2027-04-30', target: 35000, cost: 1100, score: 3 },
  { name: '광주 센터', region: '호남권', start: '2027-03-02', end: '2027-06-30', target: 28000, cost: 1050, score: 4 },
  { name: '원주 센터', region: '강원권', start: '2027-05-03', end: '2027-08-31', target: 18000, cost: 1300, score: 2 },
].map((row, i) => ({ ...row, id: i + 1 }))

export function clampField(key, value) {
  const [low, high] = LIMITS[key]
  const number = Math.round(Number(value))
  return Number.isFinite(number) ? Math.min(high, Math.max(low, number)) : low
}

export const isValidPeriod = row => Boolean(row.start && row.end && row.start <= row.end)

function dayOfYear(text) {
  const [y, m, d] = text.split('-').map(Number)
  return (Date.UTC(y, m - 1, d) - Date.UTC(y, 0, 1)) / 86_400_000
}

// 원형 차트 조각: pathLength=100 기준의 dasharray·dashoffset
export function slices(items, key) {
  const total = items.reduce((sum, item) => sum + item[key], 0)
  let start = 0
  return items.filter(item => item[key] > 0).map(item => {
    const share = item[key] * 100 / total
    const slice = { ...item, share, dash: `${share} ${100 - share}`, offset: -start }
    start += share
    return slice
  })
}

export function summarizePlan(rows, budget = BUDGET) {
  const totalTarget = rows.reduce((sum, r) => sum + r.target, 0)
  const totalCost = rows.reduce((sum, r) => sum + r.target * r.cost, 0)
  const byRegion = regionNames.map(name => {
    const local = rows.filter(r => r.region === name)
    return {
      region: name, color: regionColors[name],
      target: local.reduce((sum, r) => sum + r.target, 0),
      cost: local.reduce((sum, r) => sum + r.target * r.cost, 0),
    }
  }).filter(r => r.target > 0)

  const year = Number((rows.find(isValidPeriod)?.start ?? '2027').slice(0, 4))
  const days = (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0 ? 366 : 365
  const gantt = rows.filter(isValidPeriod).map(r => {
    const from = Math.max(0, r.start.startsWith(String(year)) ? dayOfYear(r.start) : 0)
    const to = r.end.startsWith(String(year)) ? dayOfYear(r.end) + 1 : days
    return { id: r.id, name: r.name, region: r.region, start: r.start, end: r.end, left: from * 100 / days, width: Math.max(0.8, (to - from) * 100 / days) }
  })

  const ranking = [...rows].sort((a, b) => b.score - a.score || b.target - a.target).slice(0, 3)
  return {
    year, totalTarget, totalCost,
    budgetRate: budget ? totalCost * 100 / budget : null,
    averageScore: rows.length ? rows.reduce((sum, r) => sum + r.score, 0) / rows.length : null,
    byRegion, gantt, ranking,
  }
}
