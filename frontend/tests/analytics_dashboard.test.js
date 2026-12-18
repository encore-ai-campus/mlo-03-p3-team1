import test from 'node:test'
import assert from 'node:assert/strict'
import { delaySeries, detectAnomalies, facilityView, links, monitorData, trendDays, volumeSeries } from '../src/admin/analytics/dashboard_data.js'
import { provinces, regionCenters, sitePoint, view } from '../src/admin/analytics/korea_shape.js'
import { BUDGET, clampField, initialPlan, isValidPeriod, regionNames, slices, summarizePlan } from '../src/admin/analytics/plan_metrics.js'
import { facilities, getFacility } from '../src/admin/shared/simulation.js'

test('관제 추이는 14일이며 최근 7일은 시뮬레이션 값과 같고 다시 계산해도 같다', () => {
  for (const place of facilities) {
    const series = volumeSeries(place)
    assert.equal(series.length, 14)
    assert.deepEqual(series.slice(-7), place.demand)
    assert.deepEqual(volumeSeries(place), series)
  }
  assert.deepEqual(trendDays(new Date(2026, 11, 18)).slice(0, 1).concat(trendDays(new Date(2026, 11, 18)).slice(-1)), ['12-05', '12-18'])
})

test('배송이 없는 매장은 지연율 추이가 없고 오늘 지연율은 실제 비율이다', () => {
  assert.equal(delaySeries(getFacility('ST-01')), null)
  assert.equal(delaySeries(getFacility('DC-02')).at(-1), 1.9) // 4 / 210
  assert.equal(delaySeries(getFacility('DC-01')).at(-1), 0)
})

test('관제 상태는 기존 시뮬레이션 상태와 같은 판정을 쓴다', () => {
  for (const place of facilities) assert.equal(facilityView(place).state, place.status, place.id)
  assert.deepEqual(detectAnomalies(getFacility('ST-01')).map(a => [a.level, a.type]), [['위험', '재고 부족']])
  assert.deepEqual(detectAnomalies(getFacility('DC-04')).map(a => [a.level, a.type]), [['주의', '배송 지연']])
})

test('전국 추이는 매장을 뺀 거점 합계이고 이상 징후를 모두 모은다', () => {
  const data = monitorData()
  const flows = facilities.filter(p => p.type !== '오프라인 매장')
  assert.equal(data.national.series.at(-1), flows.reduce((sum, p) => sum + p.demand.at(-1), 0))
  assert.equal(data.national.anomalies.length, data.facilities.reduce((sum, f) => sum + f.anomalies.length, 0))
})

test('관제 지도는 네트워크 화면과 같은 좌표·경계를 쓰고 모든 거점이 지도 안에 있다', () => {
  assert.equal(provinces.length, 17)
  assert.deepEqual(Object.keys(regionCenters).sort(), [...regionNames].sort())
  for (const place of facilities) {
    const [x, y] = sitePoint(place.id)
    assert.ok(x > 0 && x < view.width && y > 0 && y < view.height, place.id)
  }
  assert.ok(links.every(l => getFacility(l.from) && getFacility(l.to)))
})

test('운영 계획 합계는 목표 처리량 × 개당 물류비이고 예산 대비율을 계산한다', () => {
  const result = summarizePlan(initialPlan())
  assert.equal(result.totalTarget, 191000)
  assert.equal(result.totalCost, 204_700_000)
  assert.equal(Math.round(result.budgetRate * 10) / 10, Math.round(204_700_000 * 1000 / BUDGET) / 10)
  assert.equal(result.averageScore, 3.6)
  assert.deepEqual(result.ranking.map(r => r.name), ['대전 허브', '이천 중앙센터', '광주 센터'])
})

test('기간이 잘못된 행은 운영 기간 차트에서 빠진다', () => {
  const rows = initialPlan()
  rows[0].end = '2026-12-31'
  rows[1].start = ''
  assert.equal(isValidPeriod(rows[0]), false)
  assert.equal(summarizePlan(rows).gantt.length, 3)
  assert.ok(summarizePlan(rows).gantt.every(g => g.left >= 0 && g.left + g.width <= 100.01))
})

test('입력값은 범위 안으로 보정하고 원형 차트 조각은 100이 된다', () => {
  assert.equal(clampField('target', 999999), 100000)
  assert.equal(clampField('score', 0), 1)
  assert.equal(clampField('cost', 'abc'), 0)
  const pie = slices(summarizePlan(initialPlan()).byRegion, 'target')
  assert.ok(Math.abs(pie.reduce((sum, s) => sum + s.share, 0) - 100) < 1e-9)
  assert.equal(pie[0].offset, -0)
  assert.equal(summarizePlan([]).averageScore, null)
})
