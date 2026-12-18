import test from 'node:test'
import assert from 'node:assert/strict'
import { summarize } from '../src/admin/analytics/metrics.js'
import { positions, routes } from '../src/admin/network/routes.js'
import { facilities, getFacility } from '../src/admin/shared/simulation.js'

test('지도와 분석이 동일한 거점 ID를 사용한다', () => {
  assert.equal(new Set(facilities.map(p => p.id)).size, facilities.length)
  for (const p of facilities) {
    assert.ok(positions[p.id])
    assert.equal(p.demand.length, 7)
  }
  for (const {from,to} of routes) {
    assert.ok(facilities.includes(from) && facilities.includes(to))
  }
})

test('재고를 보관하지 않는 거점은 재고 부족 알림에서 제외한다', () => {
  assert.deepEqual(facilities.filter(p => p.status === '위험').map(p => p.id), ['ST-01'])
})

test('분모가 없는 지표와 실제 0을 구분한다', () => {
  assert.equal(summarize([getFacility('ST-01')]).delayRate, null)
  assert.equal(summarize([getFacility('HB-01')]).fillRate, null)
  assert.equal(summarize([getFacility('DC-01')]).delayRate, 0)
})

test('전국 집계는 총합 비율과 최근 3일 평균을 사용한다', () => {
  const stats = summarize([getFacility('DC-01'), getFacility('DC-02')])
  assert.equal(stats.productivity, 57.6)
  assert.equal(stats.delayRate, 0.6)
  assert.equal(stats.fillRate, 96.3)
  assert.equal(stats.forecast, 4253)
})
