import test from 'node:test'
import assert from 'node:assert/strict'
import { summarize } from '../src/admin/analytics/metrics.js'
import { roadTurn, routeLength, travel } from '../src/admin/network/drive_motion.js'
import { places, placesIn, positions, regionForFeature, regionOf, regions, routes } from '../src/admin/network/routes.js'
import korea from '../src/admin/network/korea.json' with { type: 'json' }
import { facilities, getFacility } from '../src/admin/shared/simulation.js'

test('주행 거리는 미터 기준이며 정지와 도착 시 차량은 이동하지 않는다', () => {
  assert.ok(routes.every(t => routeLength(t.path) > 0))
  assert.ok(Math.abs(routeLength([[127,37],[127,37.01]]) - 1112) < 1)
  assert.equal(travel(80,100,0).distance,80)
  assert.ok(travel(80,100,1).distance > 80)
  assert.deepEqual(travel(99,100,1),{distance:100,kph:0})
})

test('화면 좌표의 좌우 회전과 직진, 중복 지점을 구별한다', () => {
  assert.ok(roadTurn([0,1],[0,0],[1,0]) > 0)
  assert.ok(roadTurn([0,1],[0,0],[-1,0]) < 0)
  assert.equal(roadTurn([0,1],[0,0],[0,-1]),0)
  assert.equal(roadTurn([0,1],[0,1],[1,0]),0)
})

test('지도와 분석이 동일한 거점 ID를 사용한다', () => {
  assert.equal(new Set(facilities.map(p => p.id)).size, facilities.length)
  for (const p of facilities) {
    assert.ok(positions[p.id])
    assert.ok(places.some(place => place.id === p.id))
    assert.equal(p.demand.length, 7)
  }
  for (const {from,to} of routes) {
    assert.ok(places.includes(from) && places.includes(to))
  }
})

test('전국 지도는 중앙센터만 표시하고 모든 시도를 물류 권역에 연결한다', () => {
  assert.equal(placesIn().length, 6)
  assert.equal(new Set(placesIn().map(p => regionOf(p.id))).size, 6)
  assert.ok(placesIn().every(p => p.type === '중앙 물류센터'))
  assert.equal(korea.features.length, 17)
  assert.ok(korea.features.every(f => regionForFeature(f)))
  assert.equal(new Set(korea.features.map(regionForFeature)).size, regions.length)
  assert.ok(places.every(p => regionOf(p.id) && positions[p.id] && !p.type.includes('창고')))
  for (const region of regions) {
    const local = placesIn(region)
    assert.equal(local.filter(p => p.type === '중앙 물류센터').length, 1)
    assert.ok(local.some(p => p.type === '오프라인 매장'))
    assert.ok(local.some(p => p.type === '지역 물류센터'))
    assert.ok(routes.some(t => local.includes(t.from) && local.includes(t.to)))
  }
})

test('모의 거점 수량과 도로 경로의 출발·도착 좌표를 검증한다', () => {
  assert.equal(places.filter(p => p.type === '지역 물류센터').length, 25)
  assert.equal(places.filter(p => p.type === '오프라인 매장').length, 1360)
  assert.equal(new Set(places.map(p => p.id)).size, places.length)
  for (const {from,to,path} of routes) {
    assert.deepEqual(path[0], positions[from.id])
    assert.deepEqual(path.at(-1), positions[to.id])
    assert.equal(regionOf(from.id).hub === 'DC-06', regionOf(to.id).hub === 'DC-06')
    assert.ok(path.every(([x,y]) => Number.isFinite(x) && Number.isFinite(y)))
  }
  for (const r of regions) {
    assert.ok(routes.some(t => t.from.id === r.hub))
    assert.ok(routes.some(t => regionOf(t.from.id) === r && t.to.type === '오프라인 매장'))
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
