import test from 'node:test'
import assert from 'node:assert/strict'
import { effectScope, nextTick, ref } from 'vue'
import { createBehaviorTracker } from '../src/services/behavior.js'
import { findBanner, selectBannerProducts, shopBanners } from '../src/services/banner_catalog.js'
import { useSearch } from '../src/services/search.js'
import { cleanAddress, sameAddress, deliveryRegion } from '../src/services/delivery.js'
import { locationErrorMessage } from '../src/services/store_stock.js'
import { locateStore } from '../src/services/regions.js'
import { installStores } from '../src/services/catalog.js'

const memory = () => {
  const values = new Map()
  return { getItem: key => values.get(key), setItem: (key, value) => values.set(key, value) }
}
function tracker(send, extra = {}) {
  return createBehaviorTracker({ storage: memory(), sessionStorage: memory(), send,
    schedule: () => 1, cancel() {}, ...extra })
}

test('배너 추천은 실제 카탈로그에서 관련 상품만 고르고 품절과 중복을 제외한다', () => {
  const rows = [
    { id: 1, name: '선크림 SPF50', stock: 2 }, { id: 2, name: '틴트', stock: 10 },
    { id: 3, name: '알로에 수딩젤', stock: 1 }, { id: 4, name: '데오드란트', stock: 3 },
    { id: 5, name: '선스틱', stock: 0 }, { id: 6, name: 'UV 베이스', paths: [{ sub: '선케어' }], stock: 3 },
    { id: 7, name: '[선크림 세정] 클렌징폼', stock: 4 },
  ]
  assert.equal(findBanner('heatwave_care'), undefined)
  assert.equal(findBanner('holiday_gifts').name, '설날')
  assert.equal(findBanner('holiday_gifts').subtitle, '설날 필수 아이템')
  assert.deepEqual(shopBanners.map(banner => banner.id), ['holiday_gifts', 'sns_beauty', 'moisture_care', 'lip_makeup'])
  assert.deepEqual(selectBannerProducts(rows, 'missing'), [])
  assert.equal(shopBanners.length, new Set(shopBanners.map(b => b.id)).size)
  assert.deepEqual(selectBannerProducts([{ id: 8, name: '선스틱 (+립밤미니)', stock: 2 }], 'lip_makeup'), [])
})

test('수분·립을 포함한 배너의 실제 이름을 기록하고 일반 검색은 배너 유입을 지운다', async () => {
  const events = []
  const client = tracker(async (_, options) => {
    const batch = JSON.parse(options.body).events
    events.push(...batch)
    return Response.json({ data: { accepted_event_ids: batch.map(e => e.event_id) } })
  })
  client.setBanner('moisture_care')
  client.track('BANNER_CLICKED', { entry_source: 'banner' })
  client.track('PRODUCT_VIEWED', { entry_source: 'banner', product_id: 1 })
  client.setBanner(null)
  client.track('SEARCH_PERFORMED', { entry_source: 'search' })
  await client.flush()
  assert.equal(events[0].banner_name, '깊은 수분감')
  assert.equal(events[1].banner_id, 'moisture_care')
  assert.equal(events[2].banner_id, undefined)
  assert.ok(events.every(e => !('scenario_id' in e)))
})

test('응답 유실 후 재전송할 때 같은 event_id를 쓰고 4xx는 반복하지 않는다', async () => {
  const batches = []
  let calls = 0
  const client = tracker(async (_, options) => {
    batches.push(JSON.parse(options.body).events)
    if (calls++ === 0) throw Error('lost response')
    return new Response(null, { status: 422 })
  })
  client.track('PRODUCT_VIEWED', { product_id: 1, entry_source: 'direct' })
  await client.flush()
  await client.flush()
  await client.flush()
  assert.equal(calls, 2)
  assert.equal(batches[0][0].event_id, batches[1][0].event_id)
})

test('저장소를 사용할 수 없어도 메모리 식별자로 행동 수집을 시도한다', async () => {
  const unavailable = { getItem() { throw Error() }, setItem() { throw Error() } }
  let count = 0
  const client = tracker(async () => { count++; return new Response(null, { status: 400 }) },
    { storage: unavailable, sessionStorage: unavailable })
  client.track('PRODUCT_VIEWED', { product_id: 1, entry_source: 'direct' })
  await client.flush()
  assert.equal(count, 1)
})

test('출처 없는 기본 권역과 임의 권역은 행동에 넣지 않는다', async () => {
  const events = []
  const client = tracker(async (_, options) => {
    const rows = JSON.parse(options.body).events
    events.push(...rows)
    return Response.json({ data: { accepted_event_ids: rows.map(e => e.event_id) } })
  })
  client.track('PRODUCT_VIEWED', { entry_source: 'direct', product_id: 1 })
  client.setRegion(1, 'generated')
  client.track('PRODUCT_VIEWED', { entry_source: 'direct', product_id: 1 })
  client.setRegion(2, 'confirmed_store')
  client.track('PRODUCT_VIEWED', { entry_source: 'direct', product_id: 1 })
  await client.flush()
  assert.deepEqual(events.map(e => [e.region_id, e.region_source]), [[null, 'unknown'], [null, 'unknown'], [2, 'confirmed_store']])
})

test('배송지 재사용은 전체 주소로 중복을 구분하고 미확인 우편번호에 기본 권역을 붙이지 않는다', () => {
  const address = cleanAddress({ recipient: ' 테스터 ', zip: '12345', street: ' 주소 ', detail: '1층' })
  assert.equal(sameAddress(address, { ...address, recipient: '테스터' }), true)
  assert.equal(sameAddress(address, { ...address, detail: '2층' }), false)
  assert.equal(deliveryRegion('00000'), null)
  assert.equal(deliveryRegion('99999'), null)
  assert.equal(deliveryRegion('12345'), 1)
  assert.equal(deliveryRegion('25000'), 2)
  assert.equal(deliveryRegion('63000'), 6)
})

test('위치 실패는 권한 거부·위치 미수신·시간 초과를 구분해 직접 선택 경로를 안내한다', () => {
  assert.match(locationErrorMessage({ code: 1 }), /권한/)
  assert.match(locationErrorMessage({ code: 2 }), /기기/)
  assert.match(locationErrorMessage({ code: 3 }), /시간이 초과/)
})

test('IP 서비스 사용량 제한 시 임의의 매장이나 권역으로 대체하지 않는다', async t => {
  installStores([{code:'ST-QA',name:'테스트 매장',address:'서울특별시 테스트로 1',region_id:1,lat:37.5,lon:127}])
  t.mock.method(globalThis, 'fetch', async url => url === '/api/v1/user/store-stock/stores'
    ? Response.json({ data: [{code:'ST-QA',name:'테스트 매장',address:'서울특별시 테스트로 1',region_id:1,lat:37.5,lon:127}] })
    : new Response(null, { status: 429 }))
  await assert.rejects(locateStore(), /사용량이 초과/)
})

test('검색 성공만 계측하고 더 보기와 실패 후 재시도를 구분한다', async t => {
  let call = 0
  const requests = []
  t.mock.method(globalThis, 'fetch', async () => {
    if (++call === 2) return new Response(null, { status: 503 })
    return Response.json({ data: { items: [call], total: 5 } })
  })
  const scope = effectScope()
  t.after(() => scope.stop())
  let search
  scope.run(() => { search = useSearch('search/storefront/products', ref({ q: '선크림' }), 0,
    rows => rows, result => requests.push(result)) })
  const settle = async () => { await new Promise(resolve => setImmediate(resolve)); await nextTick() }
  await settle()
  await search.loadMore()
  await settle()
  assert.equal(requests.length, 1)
  assert.equal(search.failed.value, true)
  await search.retry()
  await settle()
  assert.deepEqual(requests.map(r => [r.page, r.action]), [[1, 'initial'], [2, 'retry']])
  assert.equal(requests[0].total, 5)
})

test('구버전 검색이 인기순을 거부하면 첫 페이지와 더 보기에 같은 구버전 정렬을 쓴다', async t => {
  const requestedPages = []
  t.mock.method(globalThis, 'fetch', async url => {
    const params = new URL(url, 'https://shop.test').searchParams
    const sort = params.get('sort')
    const page = Number(params.get('page') ?? 1)
    requestedPages.push([sort, page])
    if (sort === 'source_reviews') return new Response(null, {status:422})
    return Response.json({data:{items:[page],total:2}})
  })
  const scope = effectScope()
  t.after(() => scope.stop())
  const search = scope.run(() => useSearch('search/storefront/products', ref({q:'선크림',sort:'source_reviews'}),
    0, undefined, undefined, {source_reviews:'rank'}))

  await new Promise(resolve => setImmediate(resolve))
  await search.loadMore()

  assert.deepEqual(requestedPages, [['source_reviews', 1], ['rank', 1], ['rank', 2]])
  assert.deepEqual(search.results.value, [1, 2])
})

test('번호로 이동한 검색 결과는 요청한 20개 페이지로 바뀌고 실패한 페이지를 다시 요청한다', async t => {
  const requests = []
  const criteria = ref({q:'선크림', sort:'source_reviews'})
  t.mock.method(globalThis, 'fetch', async url => {
    const params = new URL(url, 'https://shop.test').searchParams
    const page = Number(params.get('page') ?? 1)
    const sort = params.get('sort')
    requests.push([params.get('q'), sort, page, params.get('page_size')])
    if (sort === 'source_reviews') return new Response(null, {status:422})
    if (page === 11 && requests.filter(request => request[2] === 11).length === 1) {
      return new Response(null, {status:503})
    }
    return Response.json({data:{items:[page * 20 - 19], total:251}})
  })
  const scope = effectScope()
  t.after(() => scope.stop())
  const search = scope.run(() => useSearch('search/storefront/products', criteria,
    0, undefined, undefined, {source_reviews:'rank'}, {pageSize:20}))
  const settle = () => new Promise(resolve => setImmediate(resolve))

  await settle()
  await search.goToPage(11)
  assert.equal(search.currentPage.value, 11)
  assert.equal(search.total.value, 251)
  assert.equal(search.failed.value, true)
  await search.retry()
  assert.deepEqual(search.results.value, [201])
  await search.goToPage(2)
  assert.deepEqual(search.results.value, [21])
  criteria.value = {q:'토너', sort:'rank'}
  await settle()
  assert.equal(search.currentPage.value, 1)
  assert.deepEqual(search.results.value, [1])
  assert.deepEqual(requests, [
    ['선크림', 'source_reviews', 1, '20'],
    ['선크림', 'rank', 1, '20'],
    ['선크림', 'rank', 11, '20'],
    ['선크림', 'rank', 11, '20'],
    ['선크림', 'rank', 2, '20'],
    ['토너', 'rank', 1, '20'],
  ])
})
