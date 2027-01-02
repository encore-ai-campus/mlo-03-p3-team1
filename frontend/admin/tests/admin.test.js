import test from 'node:test'
import { replenishment } from '../src/network/replenishment.js'
import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import { summarize } from '../src/analytics/metrics.js'
import { arrivalPlan, roadTurn, routeLength, travel } from '../src/network/drive_motion.js'
import { filterMovements, koreaDate, movements, summarizeMovements } from '../src/network/movements.js'
import { direction, filterPlaces, findPlace, places, placesIn, positions, regionForFeature, regionOf, regions, routes } from '../src/network/routes.js'
import { visibleTiles } from '../src/network/detail_tiles.js'
import { createTotals, elsewhere } from '../src/network/product_totals.js'
import { areaOf, filterByProduct, networkData, palette, regionalStock } from '../src/network/warehouse.js'
import korea from '../src/network/korea.json' with { type: 'json' }
import { facilities, getFacility } from '../src/shared/simulation.js'
import { warehouseUrl } from '../src/shared/virtual_warehouse.js'

test('권역 도넛은 중앙센터와 매장을 한 번씩 세고 상태가 없는 거점도 포함한다', () => {
  const totals = regionalStock([
    { id:'DC-01', status:'정상' }, { area:1, status:'재고 부족' },
    { area:1 }, { area:2, status:'재고 과잉' }, { area:2, status:'배송 지연' },
  ])
  assert.equal(totals.get('DC-01').total, 3)
  assert.deepEqual(totals.get('DC-01').counts, {
    '정상':1, '재고 부족':1, '재고 과잉':0, '배송 지연':0, '미집계':1,
  })
  assert.equal(totals.get('DC-02').total, 2)
  assert.equal(regionalStock([]).size, 0)
})

test('도착 예정 시간과 지연 분은 잔여 거리와 계획 시각을 기준으로 계산한다', () => {
  const now = Date.UTC(2026,11,21,14,30)
  assert.deepEqual(arrivalPlan(44000, now, now+45*60000), { eta:now+3600000, delay:15 })
  assert.deepEqual(arrivalPlan(0, now, now+60000), { eta:now, delay:0 })
  assert.equal(koreaDate(now), '2026-12-21')
  assert.equal(koreaDate(now+3600000), '2026-12-22')
})

test('모의 내역은 동일한 조건에서 재현되며 상품별 잔량과 날짜가 일치한다', () => {
  const now = Date.UTC(2026,0,1,4,30)
  const items = [{id:1, brand:'OMNI', name:'스킨', quantity:3}, {id:2, brand:'그린', name:'크림', quantity:20}]
  const rows = movements('DC-01',items,now)
  assert.deepEqual(rows, movements('DC-01',items,now))
  assert.notDeepEqual(rows, movements('DC-02',items,now))
  assert.ok(rows.length > 0)
  for (const item of items) {
    let balance = item.quantity
    for (const r of rows.filter(r => r.item === item)) {
      assert.ok(r.date >= '2025-12-03' && r.date+' '+r.time <= '2026-01-01 13:30')
      assert.equal(r.balance,balance)
      balance -= r.qty
      assert.ok(balance >= 0)
    }
  }
  const {date,kind,item} = rows[0]
  for (const term of [item.name, item.brand.toLowerCase(),String(item.id)]) {
    assert.deepEqual(filterMovements(rows,date,date,kind,term),[rows[0]])
  }
  assert.equal(filterMovements(rows,'2026-01-01','2025-12-03','','').length,0)
  assert.deepEqual(summarizeMovements([{qty:7},{qty:-4}]),{inbound:7,outbound:4,net:3})
})

test('DB 거점으로 교체하면 모의 매장과 수량이 섞이지 않고 배송 종점이 실제 좌표를 따른다', () => {
  const rows = places.filter(p => !p.id.startsWith('ST')).map(p => ({
    id:p.id, area:regions.indexOf(regionOf(p.id))+1, lon:positions[p.id][0], lat:positions[p.id][1],
  }))
  regions.forEach((r,i) => rows.push({ id:'ST-MA'+i, area:i+1, lon:positions[r.hub][0]+.02, lat:positions[r.hub][1] }))
  const { index, fleet } = networkData(rows)
  assert.equal(index.has('ST-01'), false)
  assert.equal(index.get('DC-01').stock, undefined)
  assert.equal(fleet.length,routes.length)
  for (const trip of fleet.filter(t => t.label === '매장 배송')) {
    assert.equal(areaOf(trip.to), areaOf(trip.from))
    assert.deepEqual(trip.path.at(-1),[trip.to.lon, trip.to.lat])
  }
  assert.equal(new Set(Object.values(palette)).size,5)
})

test('상품 보유 거점만 수량순으로 정렬하고 재고가 없는 상품은 빈 결과로 표시한다', () => {
  const subset = filterPlaces(places, '중앙 물류센터', '')
  const quantities = new Map([['DC-01',2],['DC-05',12],['ST-01',40]])
  assert.deepEqual(filterByProduct(subset, quantities).map(p => p.id), ['DC-05','DC-01'])
  assert.deepEqual(filterByProduct(subset, new Map()), [])
  assert.equal(filterByProduct(subset), subset)
})

test('권역, 유형, 상태, ID를 함께 적용하고 미집계와 0을 구별한다', () => {
  const stores = filterPlaces(placesIn(regions[0]), '오프라인 매장', '재고 부족', ' st-01 ')
  assert.deepEqual(stores.map(p => p.id), ['ST-01'])
  assert.equal(stores[0].pending, 0)
  assert.equal(stores[0].utilization, 10)
  assert.equal(findPlace('DC-03').status, '재고 과잉')
  assert.equal(findPlace('HB-01').utilization, null)
  assert.equal(findPlace('DC-06').status, '미집계')
  assert.equal(filterPlaces(placesIn(regions[1]), '택배 허브', '').length, 0)
})

test('동일 차량도 선택한 거점에 따라 방향이 달라진다', () => {
  for (const trip of routes) {
    assert.equal(direction(trip, trip.from), '출고')
    assert.equal(direction(trip, trip.to), '입고')
  }
})

test('전국에서는 기본 지형을 사용하고 확대 배율과 픽셀 밀도에 맞춰 타일을 선택한다', () => {
  const keys = (k, ratio) => visibleTiles({x:0,y:0,k}, 256, 256, ratio).map(t => t.key)
  assert.deepEqual(keys(1,2), [])
  assert.deepEqual(keys(2,1), ['10/866/392'])
  assert.deepEqual(keys(4,1), ['11/1732/784'])
  assert.equal(keys(2,2).length, 4)
})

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

test('관리자 주문 관리는 클레임 없는 미완료 주문만 다음 단계로 보낸다', async () => {
  const { canAdvance, stageLabel } = await import('../src/orders/order_api.js')
  assert.equal(stageLabel({ stage: 1, claim_type: null }), '상품 준비 중')
  assert.equal(stageLabel({ stage: 0, claim_type: '취소' }), '취소 완료')
  assert.equal(stageLabel({ stage: 3, claim_type: '반품' }), '반품 신청')
  assert.equal(canAdvance({ stage: 2, claim_type: null }), true)
  assert.equal(canAdvance({ stage: 3, claim_type: null }), false)
  assert.equal(canAdvance({ stage: 0, claim_type: '취소' }), false)
})

test('관리자 주문 시각은 시간대 없는 DB 값을 UTC로 보고 한국 시각으로 표시한다', async () => {
  const { orderTime } = await import('../src/orders/order_api.js')
  const expected = new Date('2026-12-21T07:22:43Z').toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', dateStyle: 'short', timeStyle: 'short' })
  assert.equal(orderTime('2026-12-21T07:22:43'), expected)
  assert.match(expected, /오후 4:22/)
  assert.equal(orderTime('2026-12-21T16:22:43+09:00'), expected)
})

test('주문 관리는 반품·교환 처리 상태를 표시하고 신청 상태만 처리 버튼을 보여준다', async () => {
  const { canAdvance, canResolve, stageLabel } = await import('../src/orders/order_api.js')
  assert.equal(stageLabel({ stage: 3, claim_type: '반품', claim_status: '완료' }), '반품 완료')
  assert.equal(stageLabel({ stage: 3, claim_type: '교환', claim_status: '거절' }), '교환 거절')
  assert.equal(stageLabel({ stage: 0, claim_type: '취소', claim_status: '완료' }), '취소 완료')
  assert.ok(canResolve({ claim_type: '반품', claim_status: '신청' }))
  assert.ok(canResolve({ claim_type: '교환' }))
  assert.ok(!canResolve({ claim_type: '반품', claim_status: '완료' }))
  assert.ok(!canResolve({ claim_type: '취소', claim_status: '완료' }))
  assert.ok(!canResolve({ claim_type: null, stage: 1 }))
  assert.ok(!canAdvance({ claim_type: '교환', claim_status: '완료', stage: 3 }))
})

test('출고 작업이 있는 주문은 출고 상태를 보여 주고 단계를 직접 바꿀 수 없다', async () => {
  const { canAdvance, movesByShipment, shipmentLabel } = await import('../src/orders/order_api.js')
  const order = { stage: 1, claim_type: null, shipment_status: 'PICKING' }
  assert.equal(shipmentLabel(order), '피킹 중')
  assert.equal(canAdvance(order), false)
  assert.equal(movesByShipment(order), true)
  // 배송이 끝났거나 취소·반품된 주문에는 단계 버튼 자체가 없다.
  assert.equal(movesByShipment({ ...order, stage: 3, shipment_status: 'DELIVERED' }), false)
  assert.equal(movesByShipment({ ...order, claim_type: '취소', shipment_status: 'CANCELED' }), false)
  // 출고 작업이 없는 주문과, 아직 이 값을 보내지 않는 이전 서버에서는 지금처럼 바꿀 수 있다.
  for (const shipment_status of [null, undefined]) {
    const plain = { ...order, shipment_status }
    assert.deepEqual([shipmentLabel(plain), canAdvance(plain), movesByShipment(plain)], ['', true, false])
  }
})

test('출고 상태 이름은 서버의 모든 상태를 다룬다', async () => {
  const { shipmentLabel } = await import('../src/orders/order_api.js')
  const statuses = ['REQUESTED', 'PICKING', 'PICKED', 'PACKING', 'PACKED', 'SHIPPED', 'DELIVERED', 'CANCELED']
  for (const shipment_status of statuses) assert.match(shipmentLabel({ shipment_status }), /^[가-힣 ]+$/)
})

test('클레임 처리는 주문별 claim 경로에 결정만 보내고 목록은 처리 상태로 거른다', async () => {
  const { listOrders, resolveClaim } = await import('../src/orders/order_api.js')
  const calls = []
  const original = globalThis.fetch
  globalThis.fetch = async (url, options) => {
    calls.push([url, options.method, options.body])
    return { ok: true, json: async () => ({ data: [] }) }
  }
  try {
    await resolveClaim({ order_id: 9 }, '거절')
    await listOrders('', '신청')
  } finally { globalThis.fetch = original }
  assert.deepEqual(calls[0], ['/api/v1/admin/orders/9/claim', 'POST', '{"decision":"거절"}'])
  assert.equal(calls[1][0], '/api/v1/admin/orders?limit=100&claim_status=%EC%8B%A0%EC%B2%AD')
})

test('문의 관리는 답변 상태로 거르고 기존 답변을 함께 보내 덮어쓰기를 막는다', async () => {
  const { answerInquiry, inquiryLabel, listInquiries } = await import('../src/inquiries/inquiry_api.js')
  assert.equal(inquiryLabel({ category: '배송', title: '언제 오나요' }), '[배송] 언제 오나요')
  assert.equal(inquiryLabel({ category: null, title: '문의' }), '문의')
  const calls = []
  const original = globalThis.fetch
  globalThis.fetch = async (url, options) => {
    calls.push([url, options.method, options.body, options.headers['X-Omni-Request']])
    return { ok: true, json: async () => ({ data: [] }) }
  }
  try {
    await listInquiries('false')
    await listInquiries()
    await answerInquiry({ inquiry_id: 4, answer: null }, '첫 답변')
    await answerInquiry({ inquiry_id: 4, answer: '첫 답변' }, '수정')
  } finally { globalThis.fetch = original }
  assert.deepEqual(calls[0], ['/api/v1/admin/inquiries?limit=50&answered=false', 'GET', undefined, '1'])
  assert.equal(calls[1][0], '/api/v1/admin/inquiries?limit=50')
  assert.deepEqual(JSON.parse(calls[2][2]), { answer: '첫 답변', expected_answer: null })
  assert.deepEqual(JSON.parse(calls[3][2]), { answer: '수정', expected_answer: '첫 답변' })
})

test('관리자 API 오류는 서버 메시지를 그대로 보여준다', async () => {
  const { adminRequest } = await import('../src/shared/admin_api.js')
  const original = globalThis.fetch
  globalThis.fetch = async () => ({ ok: false, json: async () => ({ error: { message: '답변을 저장하지 못했습니다.' } }) })
  try {
    await assert.rejects(adminRequest('/api/v1/admin/inquiries'), /답변을 저장하지 못했습니다/)
  } finally { globalThis.fetch = original }
})

test('문의 다음 페이지는 마지막 문의번호 기준으로 받고 중복 없이 이어 붙인다', async () => {
  const { appendPage, listInquiries } = await import('../src/inquiries/inquiry_api.js')
  const urls = []
  const original = globalThis.fetch
  globalThis.fetch = async url => { urls.push(url); return { ok: true, json: async () => ({ data: [] }) } }
  try { await listInquiries('false', 31) } finally { globalThis.fetch = original }
  assert.equal(urls[0], '/api/v1/admin/inquiries?limit=50&answered=false&before_id=31')
  const merged = appendPage([{ inquiry_id: 40 }, { inquiry_id: 31 }], [{ inquiry_id: 31 }, { inquiry_id: 20 }])
  assert.deepEqual(merged.map(i => i.inquiry_id), [40, 31, 20])
})

test('목록을 다시 받아도 고친 초안은 지키고 손대지 않은 초안만 최신 답변으로 바꾼다', async () => {
  const { syncDrafts } = await import('../src/inquiries/inquiry_api.js')
  const drafts = {}, pristine = {}
  syncDrafts(drafts, pristine, [{ inquiry_id: 1, answer: null }, { inquiry_id: 2, answer: '기존' }])
  assert.deepEqual(drafts, { 1: '', 2: '기존' })
  drafts[1] = '작성 중인 답변'
  syncDrafts(drafts, pristine, [{ inquiry_id: 1, answer: null }, { inquiry_id: 2, answer: '다른 관리자 수정' }])
  assert.equal(drafts[1], '작성 중인 답변')
  assert.equal(drafts[2], '다른 관리자 수정')
})

test('관리자 API 오류는 화면이 구분하도록 상태와 오류 코드를 함께 넘긴다', async () => {
  const { adminRequest } = await import('../src/shared/admin_api.js')
  const original = globalThis.fetch
  globalThis.fetch = async () => ({ ok: false, status: 409,
    json: async () => ({ error: { code: 'ANSWER_CHANGED', message: '다른 관리자가 먼저 답변을 바꿨습니다.' } }) })
  try {
    await assert.rejects(adminRequest('/api/v1/admin/inquiries/4/answer', { answer: 'x' }),
      error => error.status === 409 && error.code === 'ANSWER_CHANGED')
  } finally { globalThis.fetch = original }
})

test('관리자 문의는 공개 여부를 표시하고 공개 문의에는 개인정보 입력 주의를 띄운다', async () => {
  const { visibilityLabel, PUBLIC_ANSWER_NOTICE } = await import('../src/inquiries/inquiry_api.js')
  assert.equal(visibilityLabel({ is_public: true }), '공개')
  assert.equal(visibilityLabel({ is_public: false }), '비공개')
  assert.equal(visibilityLabel({}), '비공개')
  assert.equal(PUBLIC_ANSWER_NOTICE, '답변이 상품 상세에 공개됩니다. 개인정보를 입력하지 마세요.')
  const page = readFileSync(new URL('../src/inquiries/InquiriesPage.vue', import.meta.url), 'utf8')
  assert.match(page, /<p v-if="inquiry\.is_public" class="publicNotice" role="note">\{\{ PUBLIC_ANSWER_NOTICE \}\}<\/p>/)
  assert.match(page, /\{\{ visibilityLabel\(inquiry\) \}\}/)
})


test('내일 출고 전 부족과 3일 내 추가 발주량을 구분하고 늦은 입고로 긴급분을 상쇄하지 않는다', () => {
  const now = Date.UTC(2026,11,21)
  const item = {id:1,quantity:2}
  const history = [{item,qty:-14,date:koreaDate(now,7)}]
  const plan = days => replenishment({pending:5,expected:10,days},[item],history,now)[0]
  assert.equal(plan(1).action,'입고 확인')
  assert.equal(plan(1).reorder,0)
  assert.equal(plan(2).urgent,3)
  assert.equal(plan(2).reorder,3)
  assert.equal(plan(4).reorder,7)
  assert.equal(plan(null).reorder,7)
})

test('계획 미집계와 예정 없음 구분, 완료된 7일 출고량으로 수요 추정 및 모의 계획 총량 보존', () => {
  const now = Date.UTC(2026,11,21)
  const items = [{id:1,quantity:1},{id:2,quantity:20}]
  const history = [0,1,8].map(d => ({item:items[0],qty:-9,date:koreaDate(now,d)}))
  const [risk] = replenishment({},items,history,now)
  assert.equal(risk.incoming,null)
  assert.equal(risk.outbound,2)
  assert.equal(risk.reorder,4)
  const rows = replenishment({pending:3,expected:0},items,[],now)
  assert.equal(rows[0].incoming,0)
  assert.equal(rows.reduce((sum,r) => sum+r.outbound,0),3)
  assert.deepEqual(replenishment({},[],[],now),[])
})

test('상품 등록은 제공고시 13개 항목을 백엔드 스키마와 같은 이름·길이로 함께 보낸다', async () => {
  const { disclosureFields, emptyDisclosure } = await import('../src/products/disclosure_fields.js')
  const schema = readFileSync(new URL('../../../backend/services/product/schemas/product.py', import.meta.url), 'utf8')
    .split('class ProductDisclosure(BaseModel):')[1].split('class ProductCreate')[0]
  const limits = Object.fromEntries([...schema.matchAll(/(\w+): str = Field\(min_length=1, max_length=(\d+)\)/g)]
    .map(([, key, max]) => [key, Number(max)]))
  assert.equal(disclosureFields.length, 13)
  assert.deepEqual(Object.fromEntries(disclosureFields.map(f => [f.key, f.max])), limits)
  assert.equal(emptyDisclosure().customized_seller, '해당 없음')
  assert.equal(emptyDisclosure().ingredients, '')
  assert.notEqual(emptyDisclosure(), emptyDisclosure())
})

test('상품 등록 서버 오류를 항목별 안내로 바꾸고 모르는 항목은 건너뛴다', async () => {
  const { serverErrors } = await import('../src/products/form_errors.js')
  assert.deepEqual(serverErrors([
    { type: 'string_too_short', loc: ['body', 'disclosure', 'ingredients'] },
    { type: 'missing', loc: ['body', 'disclosure', 'directions'] },
    { type: 'string_too_long', loc: ['body', 'disclosure', 'customer_service_phone'], ctx: { max_length: 30 } },
    { type: 'url_parsing', loc: ['body', 'image_url'] },
    { type: 'value_error', loc: ['body'], msg: 'Value error, 판매가는 정상가 이하여야 합니다.' },
    { type: 'missing', loc: ['body', 'unknown'] },
  ]), {
    'disclosure.ingredients': '전성분을 입력해 주세요.',
    'disclosure.directions': '사용 방법을 입력해 주세요.',
    'disclosure.customer_service_phone': '소비자 상담 전화번호를 30자 이하로 입력해 주세요.',
    image_url: '이미지 주소 값을 확인해 주세요.',
    sale_price: '판매가는 정상가 이하여야 합니다.',
  })
  assert.deepEqual(serverErrors(undefined), {})
})

test('상품 등록 입력란은 공백·범위·주소 오류를 항목 이름과 함께 안내한다', async () => {
  const { inputError } = await import('../src/products/form_errors.js')
  const el = (name, value, validity = { valid: true }, more = {}) => ({ name, value, validity, required: true, type: 'text', ...more })
  assert.equal(inputError(el('disclosure.ingredients', '  \n')), '전성분을 입력해 주세요.')
  assert.equal(inputError(el('category_id', '', { valueMissing: true }, { type: 'select-one' })), '카테고리를 선택해 주세요.')
  assert.equal(inputError(el('quantity', '-1', { rangeUnderflow: true }, { min: '0', max: '1000000' })),
    '입고 수량에는 0~1,000,000 사이의 정수를 입력해 주세요.')
  assert.match(inputError(el('image_url', 'bad', { typeMismatch: true }, { required: false })), /https:\/\//)
  assert.equal(inputError(el('image_url', '', { valid: true }, { required: false })), '')
  assert.equal(inputError(el('brand_name', '브랜드')), '')
})

async function withFetch(reply, run) {
  const api = await import('../src/shared/admin_api.js')
  const original = globalThis.fetch
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push([url, options])
    const [status, body] = reply(url)
    return { ok: status < 400, status, json: async () => JSON.parse(body) }
  }
  api.admin.value = null
  api.expired.value = false
  try { await run(api, calls) } finally { globalThis.fetch = original }
}

test('작업 중 401은 로그인 만료로 표시하고 로그인 실패 401은 서버 문구만 보여준다', () =>
  withFetch(() => [401, '{"error":{"code":"ADMIN_UNAUTHORIZED","message":"이메일 또는 비밀번호를 확인해 주세요."}}'], async api => {
    await assert.rejects(api.login('a@example.com', 'x'), /이메일 또는 비밀번호/)
    assert.equal(api.expired.value, false)
    await assert.rejects(api.adminRequest('/api/v1/admin/orders'), /로그인이 만료되었습니다/)
    assert.equal(api.expired.value, true)
  }))

test('로그인하지 않은 것과 서버에 연결하지 못한 것을 구분한다', async () => {
  await withFetch(() => [401, '{}'], async api => assert.equal(await api.checkSession(), false))
  await withFetch(() => [503, '{}'], api => assert.rejects(api.checkSession()))
  await withFetch(() => [200, '<html>'], api => assert.rejects(api.checkSession(), /연결하지 못했습니다/))
})

test('로그인 후 돌아갈 주소는 관리자 사이트 안의 경로만 받는다', async () => {
  const { returnPath } = await import('../src/shared/admin_api.js')
  for (const path of ['/admin', '/admin/orders?facility=DC-01', '/admin/network/stock']) assert.equal(returnPath(path), path)
  for (const path of [undefined, ['/admin/orders'], 'https://evil.example', '//evil.example', '/administrator', '/server', '/admin/login?next=/admin'])
    assert.equal(returnPath(path), '/admin')
})

// 페이지를 비우면 모듈 상태가 바뀌므로 테스트마다 새로 불러온다. moves에는 새로 연 주소를 남긴다.
let fresh = 0
async function withSession(run) {
  const names = ['fetch', 'location', 'sessionStorage', 'document', 'BroadcastChannel']
  const original = names.map(name => [name, Object.getOwnPropertyDescriptor(globalThis, name)])
  const page = { moves: [], calls: [], server: null, stored: new Map(), posted: [] }
  const define = (name, value) => Object.defineProperty(globalThis, name, { value, configurable: true, writable: true })
  define('fetch', async (url, options) => {
    page.calls.push(`${options.method} ${url}`)
    page.headers = options.headers
    const [status, data, code] = await page.reply(url)
    return { ok: status < 400, status, json: async () => status < 400 ? { data } : { error: { code, message: '서버 문구' } } }
  })
  // 기본 서버: 로그인은 page.next로 바뀌고, 세션은 page.server를 돌려준다.
  page.reply = url => {
    if (url.endsWith('/login')) page.server = page.next
    return page.server || !url.includes('/admin/') ? [200, url.includes('/auth/') ? page.server : 'ok'] : [401, null, 'ADMIN_UNAUTHORIZED']
  }
  define('location', { replace: path => page.moves.push(path), reload: () => page.moves.push('reload') })
  define('sessionStorage', { setItem: (k, v) => page.stored.set(k, v), getItem: k => page.stored.get(k) ?? null, removeItem: k => page.stored.delete(k) })
  define('document', { hidden: false, addEventListener: (_, listener) => { page.wake = listener } })
  define('BroadcastChannel', class { constructor() { page.channel = this } postMessage(data) { page.posted.push(data) } })
  try {
    const api = await import(`../src/shared/admin_api.js?fresh=${fresh += 1}`)
    api.watchSession()
    try { await run(api, page) } finally { api.discard() } // 만료 타이머를 끈다.
  } finally {
    for (const [name, value] of original) value ? Object.defineProperty(globalThis, name, value) : delete globalThis[name]
  }
}
const A = { admin_id: 1, name: '홍길동', expires_in: 3600 }
const B = { admin_id: 2, name: '홍길동', expires_in: 3600 }
const settle = () => new Promise(resolve => setTimeout(resolve, 5))

test('로그인하면 관리자를 저장하고 토큰 없이 확인용 헤더만 보낸다', () => withSession(async (api, page) => {
  page.next = A
  await api.login('a@example.com', 'pw')
  assert.deepEqual([api.admin.value, api.locked.value, page.calls], [A, false, ['POST /api/v1/admin/auth/login']])
  assert.deepEqual(page.headers, { 'Content-Type': 'application/json', 'X-Omni-Request': '1' })
}))

test('만료 후 같은 관리자가 로그인하면 초안을 두고, 동명이인이 로그인하면 화면을 비운다', () => withSession(async (api, page) => {
  page.server = A
  await api.checkSession()
  page.server = null
  await assert.rejects(api.adminRequest('/api/v1/admin/orders'), /만료/)
  assert.equal(api.expired.value, true)
  page.next = A
  await api.login('a@example.com', 'pw')
  assert.deepEqual([api.expired.value, api.renewals.value, page.moves], [false, 1, []])
  assert.deepEqual(page.posted, ['login'])
  page.next = B
  await api.login('b@example.com', 'pw')
  assert.deepEqual(page.moves, ['reload'])
  assert.deepEqual([api.takeChangedNotice(), api.takeChangedNotice()], [true, false])
}))

test('관리자 번호나 남은 시간이 없으면 이름이 같아도 열지 않고 저장도 막는다', async () => {
  const url = '/api/v1/admin/orders'
  for (const old of [{ name: '홍길동' }, { admin_id: 1, name: '홍길동' }, { name: '홍길동', expires_in: 3600 },
    { ...A, admin_id: -1 }, { ...A, admin_id: '1' }, { ...A, name: ' ' }, { ...A, expires_in: -5 }, { ...A, expires_in: 1.5 }, { ...A, expires_in: 86401 }]) {
    await withSession(async (api, page) => {
      page.server = page.next = old
      await assert.rejects(api.checkSession(), /관리자 정보를 모두/)
      await assert.rejects(api.login('a@example.com', 'pw'), e => e.incomplete)
      assert.equal(api.admin.value, null)
      // 쓰던 중에 이전 버전으로 바뀌어도 초안은 두고 가린다.
      page.server = page.next = A
      await api.login('a@example.com', 'pw')
      page.server = page.next = old
      await assert.rejects(api.adminRequest(url, {}), e => e.unsent)
      assert.deepEqual([api.locked.value, api.verification.value, page.moves], [true, 'failed', []])
      await assert.rejects(api.login('a@example.com', 'pw'))
      assert.equal(api.locked.value, true)
      assert.equal(page.calls.includes(`POST ${url}`), false)
      page.server = A
      await api.checkNow()
      assert.equal(api.locked.value, false)
    })
  }
})

test('탭으로 돌아오면 확인이 끝날 때까지 가리고, 연결 실패는 만료와 구분해 다시 시도한다', () => withSession(async (api, page) => {
  page.server = A
  await api.checkSession()
  const reply = page.reply
  let fail
  page.reply = () => new Promise((_, reject) => { fail = () => reject(new TypeError('Failed to fetch')) })
  page.wake()
  assert.deepEqual([api.locked.value, api.verification.value], [true, 'checking'])
  await settle()
  fail()
  await settle()
  assert.deepEqual([api.locked.value, api.verification.value, api.expired.value], [true, 'failed', false])
  page.reply = reply
  await api.checkNow()
  assert.deepEqual([api.locked.value, page.moves], [false, []])
  page.reply = () => [503, null]
  await api.checkNow()
  assert.equal(api.verification.value, 'failed')
  page.reply = reply
  page.server = B
  await api.checkNow()
  assert.deepEqual([page.moves, api.locked.value], [['reload'], true]) // 새로 열릴 때까지 가린다.
}))

test('겹친 확인은 마지막 결과만 반영한다', () => withSession(async (api, page) => {
  page.server = A
  await api.checkSession()
  const reply = page.reply
  let fail
  page.reply = () => new Promise((_, reject) => { fail = () => reject(new TypeError('Failed to fetch')) })
  const slow = api.checkNow()
  await settle()
  page.reply = reply
  await api.checkNow()
  fail()
  await slow
  assert.equal(api.locked.value, false)
}))

test('저장 직전 확인의 늦은 응답은 그 뒤에 알게 된 로그아웃과 계정 변경을 되돌리지 않는다', async () => {
  const url = '/api/v1/admin/orders'
  for (const [change, moves] of [
    [page => { page.server = B; page.channel.onmessage({ data: 'login' }) }, ['reload']],
    [page => { page.server = null; page.channel.onmessage({ data: 'logout' }) }, ['/admin/login']],
    [page => { page.server = null; page.wake() }, []],
  ]) {
    await withSession(async (api, page) => {
      page.server = A
      await api.checkSession()
      const reply = page.reply
      let answer
      page.reply = () => new Promise(resolve => { answer = () => resolve([200, A]) })
      const save = api.adminRequest(url, {}).then(() => 'sent', () => 'refused')
      await settle()
      page.reply = reply
      change(page)
      await settle()
      answer() // A로 로그인해 있다는 이전 응답
      await Promise.race([save, settle()])
      assert.deepEqual([api.locked.value, page.moves], [true, moves])
      assert.equal(page.calls.includes(`POST ${url}`), false)
    })
  }
})

test('같은 관리자의 확인이 겹쳐도 변경 요청은 각각 한 번씩 보낸다', () => withSession(async (api, page) => {
  const url = '/api/v1/admin/orders'
  page.server = A
  await api.checkSession()
  await Promise.all([api.adminRequest(url, {}), api.adminRequest(url, {}), api.checkNow()])
  assert.equal(page.calls.filter(call => call === `POST ${url}`).length, 2)
  assert.equal(api.locked.value, false)
}))

test('다른 탭에서 계정이 바뀌었거나 로그인을 확인하지 못하면 변경 요청을 보내지 않는다', () => withSession(async (api, page) => {
  const url = '/api/v1/admin/inquiries/1/answer'
  const { noAnswer } = await import('../src/products/product_api.js')
  page.server = A
  await api.checkSession()
  assert.equal(await api.adminRequest(url, {}), 'ok')
  const reply = page.reply
  page.reply = () => { throw new TypeError('Failed to fetch') }
  await assert.rejects(api.adminRequest(url, {}), e => /저장하지 않았습니다/.test(e.message) && !noAnswer(e))
  page.reply = reply
  page.server = null
  await assert.rejects(api.adminRequest(url, {}), e => /만료/.test(e.message) && !noAnswer(e))
  page.server = B
  await assert.rejects(api.adminRequest(url, {}))
  assert.deepEqual(page.moves, ['reload'])
  await assert.rejects(api.adminRequest(url, {})) // 새로 여는 동안에도 보내지 않는다.
  assert.equal(page.calls.filter(call => call === `POST ${url}`).length, 1)
}))

test('계정이 바뀐 뒤 도착한 이전 요청의 응답은 화면에 넘기지 않는다', () => withSession(async (api, page) => {
  page.server = A
  await api.checkSession()
  let release
  const reply = page.reply
  page.reply = url => url.endsWith('/orders') ? new Promise(resolve => { release = () => resolve([200, '이전 주문']) }) : reply(url)
  let shown = false
  api.adminRequest('/api/v1/admin/orders').finally(() => { shown = true })
  await settle()
  page.next = B
  await api.login('b@example.com', 'pw')
  release()
  await settle()
  assert.equal(shown, false)
}))

test('다시 로그인하기 전에 보낸 요청의 늦은 401은 새 로그인을 만료시키지 않는다', () => withSession(async (api, page) => {
  page.server = page.next = A
  await api.checkSession()
  let release
  const reply = page.reply
  page.reply = url => url.endsWith('/orders') ? new Promise(resolve => { release = () => resolve([401, null]) }) : reply(url)
  const late = assert.rejects(api.adminRequest('/api/v1/admin/orders'))
  await settle()
  await api.login('a@example.com', 'pw')
  release()
  await late
  assert.equal(api.expired.value, false)
}))

test('다른 탭의 로그인은 계정을 확인하고, 로그아웃은 화면을 비운다', async () => {
  await withSession(async (api, page) => {
    page.server = A
    await api.checkSession()
    api.expired.value = true
    page.channel.onmessage({ data: 'login' })
    await settle()
    assert.deepEqual([api.expired.value, page.moves], [false, []])
    page.server = B
    page.channel.onmessage({ data: 'login' })
    await settle()
    assert.deepEqual(page.moves, ['reload'])
  })
  await withSession(async (api, page) => {
    page.server = A
    await api.checkSession()
    page.channel.onmessage({ data: 'logout' })
    assert.deepEqual(page.moves, ['/admin/login'])
  })
  await withSession(async (api, page) => {
    page.server = A
    await api.checkSession()
    page.reply = () => { throw new TypeError('Failed to fetch') }
    page.channel.onmessage({ data: 'login' }) // 확인하지 못하면 가린다.
    await settle()
    assert.equal(api.verification.value, 'failed')
    await assert.rejects(api.logout())
    assert.deepEqual([page.moves, page.posted], [[], []])
  })
})

test('요청이 없어도 만료 시각이 되면 가리고, 탭으로 돌아올 때 다시 확인한다', () => withSession(async (api, page) => {
  page.server = { ...A, expires_in: 1 }
  await api.checkSession()
  page.server = null
  assert.equal(api.expired.value, false)
  await new Promise(resolve => setTimeout(resolve, 1050))
  assert.equal(api.expired.value, true)
  page.server = A // 다른 탭에서 다시 로그인했다.
  page.wake()
  await settle()
  assert.equal(api.expired.value, false)
}))

test('등록 결과를 모르는 실패만 응답 유실로 본다', async () => {
  const { noAnswer } = await import('../src/products/product_api.js')
  for (const error of [{}, { status: 200 }, { status: 502 }, { status: 504 }]) assert.equal(noAnswer(error), true)
  for (const error of [{ status: 401 }, { status: 409 }, { status: 422 }, { unsent: true }]) assert.equal(noAnswer(error), false)
})

test('물류센터 운영관리는 보고 있는 센터의 시뮬레이션으로 연결한다', () => {
  assert.equal(warehouseUrl(), '/warehouse/')
  assert.equal(warehouseUrl({ id: 'DC-05', type: '중앙 물류센터' }), '/warehouse/?center=DC-05')
})

test('시뮬레이션이 없는 거점에는 물류센터 운영관리 주소를 만들지 않는다', () => {
  // 시뮬레이션은 모르는 센터 코드를 받으면 자유 플레이로 열린다.
  const source = readFileSync(new URL('../../warehouse/src/center/centers.ts', import.meta.url), 'utf8')
  const supported = [...source.matchAll(/id: '([^']+)', name:/g)].map(match => match[1])
  assert(supported.length > 0)
  assert.deepEqual(places.filter(p => warehouseUrl(p)).map(p => p.id).sort(), supported.sort())
  for (const type of ['오프라인 매장', '지역 물류센터', '택배 허브', '배송 터미널']) {
    assert.equal(warehouseUrl({ id: 'DC-01', type }), null, type)
  }
})

test('오프라인 매장 목록은 주소·규모·실행 상태를 함께 필터링하고 고객 수로 정렬한다', async () => {
  const { filterAndSortStores, storeRegionOptions } = await import('../src/network/store_simulation_list.js')
  const stores = [
    { warehouse_id: 'ST-3', name: '을지로점', address: '서울특별시 중구 을지로 2', size: 'large', running: true, visitor_count: 12 },
    { warehouse_id: 'ST-1', name: '강남점', address: ' 서울특별시 강남구 테헤란로 1', size: 'large', running: true, visitor_count: 16 },
    { warehouse_id: 'ST-2', name: '수원점', address: '경기도 수원시 장안로 1', size: 'medium', running: false, visitor_count: 7 },
    { warehouse_id: 'ST-4', name: '테스트점', address: null, size: 'small', running: false, visitor_count: 0 },
  ]
  const ids = rows => rows.map(row => row.warehouse_id)
  assert.deepEqual(new Map(storeRegionOptions(stores)), new Map([['경기도', 1], ['서울특별시', 2], ['주소 미등록', 1]]))
  assert.deepEqual(ids(filterAndSortStores(stores, { region: '서울특별시', size: 'large', state: 'running', sort: 'visitors-desc' })), ['ST-1', 'ST-3'])
  assert.deepEqual(ids(filterAndSortStores(stores, { query: '서울 을지로', region: '서울특별시' })), ['ST-3'])
  assert.deepEqual(ids(filterAndSortStores(stores, { state: 'stopped', sort: 'size-asc' })), ['ST-4', 'ST-2'])
  assert.deepEqual(ids(filterAndSortStores(stores, { query: 'ST-2', region: '서울특별시' })), [])
  assert.deepEqual(ids(stores), ['ST-3', 'ST-1', 'ST-2', 'ST-4'])
})

test('보이는 상품의 전체 재고만 한 번씩 조회', async () => {
  const calls = []
  let answer = ids => Object.fromEntries(ids.map(id => [id, id * 10]))
  const totals = createTotals(async ids => { calls.push(ids); return answer(ids) })
  await totals.load([1, 2])
  await totals.load([1, 2])
  await totals.load([2, 3])
  assert.deepEqual(calls, [[1, 2], [3]])
  assert.deepEqual([1, 2, 3, 4].map(totals.of), [10, 20, 30, undefined])

  // 조회가 실패해도 표는 그대로 두고, 다시 보일 때 다시 묻는다.
  answer = () => { throw new Error('연결 실패') }
  await totals.load([4])
  assert.equal(totals.of(4), undefined)
  answer = ids => Object.fromEntries(ids.map(id => [id, 7]))
  await totals.load([4])
  assert.equal(totals.of(4), 7)

  // 입고·이동 뒤에는 새 값을 읽고, 그 전에 보낸 조회의 늦은 답은 버린다.
  let late
  answer = () => new Promise(resolve => { late = resolve })
  const old = totals.load([5])
  totals.clear()
  late({ 5: 1 })
  await old
  assert.deepEqual([1, 5].map(totals.of), [undefined, undefined])
})

test('타 거점 재고는 전국 합계가 거점 수량보다 작으면 0개가 아니라 모르는 값으로 둔다', () => {
  assert.equal(elsewhere(120, 100), 20)
  assert.equal(elsewhere(100, 100), 0)
  // 거점 재고를 읽은 뒤 출고되어 합계가 더 작아진 경우. 0으로 보이면 품절로 오인한다.
  assert.equal(elsewhere(70, 100), null)
  assert.equal(elsewhere(undefined, 100), null)
})
