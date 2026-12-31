import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, rmSync, writeFileSync } from 'node:fs'
import { compileScript, parse } from 'vue/compiler-sfc'
import vue from '@vitejs/plugin-vue'
import { createServer } from 'vite'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { categories, products, byId, storeList, stores, storeRegions, gyeonggiCities, regionalStores as catalogRegions, installStores, closestStores, nearestStores, installCatalog, rememberProducts, buyLimit, fetchStock, createStockTracker } from '../src/services/catalog.js'
import {orderStatus, koreaDay} from '../src/services/account.js'
import {storeDisplayName} from '../src/services/store_stock.js'
import { appendBoard, fetchProductStats } from '../src/services/product_board.js'
import { productDisplay } from '../src/services/catalog.js'

test('리뷰·문의의 다음 페이지를 붙여도 이미 받은 원본 목록은 바뀌지 않는다', () => {
  const board = {total: 12, items: Array.from({length:12}, (_, id) => ({id}))}
  const first = board.items.slice(0, 10)
  const next = appendBoard(first, board.items.slice(9), item => item.id)
  assert.deepEqual(next, board.items)
  assert.equal(first.length, 10)
  assert.equal(board.items.length, 12)
})

test('상세 응답의 가격과 허용된 상품 이미지로 표시 정보를 다시 계산한다', () => {
  const image = 'https://www.omni.o-r.kr/product-images/detail.jpg'
  const display = productDisplay({ list: 10000, price: 7500, image })
  assert.equal(display.sale, 25)
  assert.equal(display.photo.backgroundImage, 'url("' + image + '")')
  assert.equal(productDisplay({ image: 'https://example.com/other.jpg' }).photo.backgroundImage, 'none')
})

test('선택한 상품 상세에서만 고시를 받아오고 조회 오류와 미등록을 구분한다', async t => {
  t.mock.method(globalThis, 'fetch', async url => {
    if (url === '/api/v1/user/products/1/stats') {
      return Response.json({ data: { disclosure: { ingredients: '정제수' }, stock: 4 } })
    }
    if (url === '/api/v1/user/products/2/stats') return Response.json({ data: { disclosure: null } })
    return new Response(null, { status: 503 })
  })
  assert.deepEqual(await fetchProductStats(1), { disclosure: { ingredients: '정제수' }, stock: 4 })
  assert.equal((await fetchProductStats(2)).disclosure, null)
  await assert.rejects(fetchProductStats(3), /상품 상세 조회 실패/)
})

test('쇼핑몰 초기 화면에 필요한 메뉴와 상품 필터 상태가 선언되어 있다', () => {
  const source = readFileSync(new URL('../src/views/BeautyShop.vue', import.meta.url), 'utf8')
  const { descriptor } = parse(source, { filename: 'BeautyShop.vue' })
  const { bindings } = compileScript(descriptor, { id: 'beauty-shop' })
  for (const name of ['menuOpen', 'hasTool', 'selectedBrands', 'expandedBrands', 'topVisible']) {
    assert.ok(Object.hasOwn(bindings, name), `${name} 선언이 필요합니다.`)
  }
})

test('매장 표시 이름에서 주소와 일치하는 건물번호 표기만 제거한다', () => {
  assert.equal(storeDisplayName({name: '\uc62c\ub9ac\ube0c\uc601 상계2동 · 65', address: '서울특별시 노원구 상계로 65'}), '엄니도영 상계2동')
  assert.equal(storeDisplayName({name: '\uc62c\ub9ac\ube0c\uc601 천곡동 · 113-4', address: '강원특별자치도 동해시 한섬로 113-4'}), '엄니도영 천곡동')
  assert.equal(storeDisplayName({name: '\uc62c\ub9ac\ube0c\uc601 화곡역점', address: '서울특별시 강서구 화곡로 65'}), '엄니도영 화곡역점')
  assert.equal(storeDisplayName({name: '\uc62c\ub9ac\ube0c\uc601 상계2동 · 65', address: '서울특별시 노원구 상계로 165'}), '엄니도영 상계2동 · 65')
  assert.equal(storeDisplayName({name: '\uc62c\ub9ac\ube0c\uc601 상계2동 · 65', address: null}), '엄니도영 상계2동 · 65')
})

// DB 매장 목록 API(/api/v1/user/store-stock/stores) 응답과 같은 모양. 좌표는 DECIMAL이라 문자열로 온다.
const STORE_ROWS = [
  {code: 'ST-MA02', name: '\uc62c\ub9ac\ube0c\uc601 상계2동 · 65', region_id: 1, address: '서울특별시 노원구 상계로 65', lat: '37.6543', lon: '127.0608'},
  {code: 'ST-MA01', name: '\uc62c\ub9ac\ube0c\uc601 화곡역점', region_id: 1, address: '서울특별시 강서구 화곡로 149', lat: '37.5413', lon: '126.8403'},
  {code: 'ST-MA03', name: '\uc62c\ub9ac\ube0c\uc601 수원역점', region_id: 1, address: '경기도 수원시 팔달구 덕영대로 924', lat: '37.2659', lon: '127.0001'},
  {code: 'ST-MA04', name: '\uc62c\ub9ac\ube0c\uc601 정자역점', region_id: 1, address: '경기도 성남시 분당구 성남대로331번길 7', lat: '37.3670', lon: '127.1080'},
  {code: 'ST-MA05', name: '\uc62c\ub9ac\ube0c\uc601 부평역점', region_id: 1, address: '인천광역시 부평구 광장로 16', lat: '37.4895', lon: '126.7245'},
  {code: 'ST-MA06', name: '\uc62c\ub9ac\ube0c\uc601 서면점', region_id: 4, address: '부산광역시 부산진구 중앙대로 692', lat: '35.1577', lon: '129.0596'},
  {code: 'ST-MA07', name: '\uc62c\ub9ac\ube0c\uc601 제주시청점', region_id: 6, address: '제주특별자치도 제주시 중앙로 1', lat: '33.4996', lon: '126.5312'},
]

test('DB 매장 목록으로 매장 ID·이름·권역·경기 시 목록을 만든다', () => {
  installStores(STORE_ROWS)
  assert.deepEqual(storeList.map(b => b.i), ['ST-MA01', 'ST-MA02', 'ST-MA03', 'ST-MA04', 'ST-MA05', 'ST-MA06', 'ST-MA07'])
  assert.equal(stores['ST-MA02'], '엄니도영 상계2동')  // 주소와 같은 건물번호 표기는 뗀다
  assert.deepEqual(storeList.map(b => b.region), ['서울', '서울', '경기', '경기', '인천', '경상', '제주'])
  assert.deepEqual([...gyeonggiCities], ['성남시', '수원시'])
  assert.equal(typeof storeList[0].lat, 'number')
  assert.deepEqual(Object.keys(catalogRegions), storeRegions)
  assert.deepEqual(catalogRegions['경기'].map(b => b.i), ['ST-MA03', 'ST-MA04'])
  assert.deepEqual(catalogRegions['강원'], [])
  // 다시 받으면 이전 목록을 모두 바꾼다.
  installStores(STORE_ROWS.slice(0, 1))
  assert.deepEqual(Object.keys(stores), ['ST-MA02'])
  installStores(STORE_ROWS)
})

test('가까운 매장 추천은 품절 매장을 제외하고 직선거리순으로 최대 세 곳을 반환한다', () => {
  installStores(STORE_ROWS)
  const origin = storeList.find(b => b.i === 'ST-MA01')
  const stock = {'ST-MA01': 0, 'ST-MA02': 3, 'ST-MA05': 2, 'ST-MA06': 9}
  const nearby = closestStores(origin, storeList, b => stock[b.i] ?? 0)
  assert.deepEqual(nearby.map(b => b.i), ['ST-MA05', 'ST-MA02', 'ST-MA06'])
  assert.ok(nearby[0].distance <= nearby[1].distance && nearby[1].distance <= nearby[2].distance)
  const closest = nearestStores(origin)[0]
  assert.equal(closest.i, origin.i)
  assert.equal(closest.distance, 0)
  assert.equal(closest.stock, null)
})

test('목록 위치와 무관하게 상품 ID와 복수 카테고리를 유지한다',()=>{
  assert.equal(products.length,0)
  installCatalog({
    categories:[{id:10,name:'색조',parent:null},{id:11,name:'립',parent:10},{id:12,name:'치크',parent:10}],
    products:[{id:97,category:11,price:8000,list:10000,brand:'A',name:'B'}],
    links:[{id:97,category:11,position:2},{id:97,category:12,position:1}],
  })
  assert.equal(products.length,1)
  assert.equal(byId[97].sale,20)
  assert.deepEqual(byId[97].paths.map(p=>p.sub),categories[0].subs)
  assert.equal(byId[0],undefined)
})

test('검색 응답의 최신 상품 정보로 기존 상품을 갱신하고 새 상품을 추가한다',()=>{
  const before=byId[97]
  const found=rememberProducts([
    {id:97,category:11,price:5000,list:10000,brand:'A',name:'B2',links:[{category:12,position:3}]},
    {id:98,category:12,price:7000,list:7000,brand:'C',name:'D',links:[]},
    {id:99,category:404,price:1,list:1,brand:'E',name:'F',links:[]},
  ])
  assert.deepEqual(found.map(p=>p.id),[97,98])
  assert.equal(found[0],before)
  assert.equal(byId[97].name,'B2')
  assert.equal(byId[97].sale,50)
  assert.deepEqual(byId[97].paths.map(p=>[p.sub,p.rank]),[['치크',3],['립',99999]])
  assert.equal(byId[97].links,undefined)
  assert.equal(byId[98].group,0)
  assert.equal(products.length,2)
  assert.equal(byId[99],undefined)
  assert.deepEqual(rememberProducts([98,12345]).map(p=>p.id),[98])
})

test('쇼핑몰 서버와 원본 자료의 상품 이미지만 표시한다',()=>{
  const shown=image=>rememberProducts([{id:96,category:11,price:1,list:1,brand:'A',name:'B',image,links:[]}])[0].photo.backgroundImage
  for(const url of ['https://www.omni.o-r.kr/product-images/product_000019.jpg','https://image.oliveyoung.co.kr/a/b.jpg'])
    assert.equal(shown(url),`url("${url}")`)
  for(const url of [null,'','http://www.omni.o-r.kr/product-images/a.jpg','https://www.omni.o-r.kr/other/a.jpg',
    'https://www.omni.o-r.kr.evil.com/product-images/a.jpg','https://evil.com/https://www.omni.o-r.kr/product-images/a.jpg'])
    assert.equal(shown(url),'none',String(url))
})

test('온라인 재고로 구매 가능 수량을 정하고 재고를 모르면 기존 최대 20개를 쓴다',()=>{
  assert.equal(buyLimit({stock:0}),0)
  assert.equal(buyLimit({stock:3}),3)
  assert.equal(buyLimit({stock:500}),20)
  assert.equal(buyLimit({}),20)
  assert.equal(buyLimit(undefined),20)
})

test('품절 상품은 주문 메뉴 대신 비활성 품절 버튼을 보여준다',()=>{
  const source=readFileSync(new URL('../src/components/BuyChoice.vue', import.meta.url),'utf8')
  assert.match(source,/v-if="soldOut" class="buyNow" disabled>품절</)
  assert.match(source,/v-if="open && !soldOut"/)
})

test('상품 상세 주문 메뉴에서 장바구니 추가 후 장바구니 화면으로 이동한다',()=>{
  const source=readFileSync(new URL('../src/views/BeautyShop.vue', import.meta.url),'utf8')
  assert.match(source,/<BuyChoice :sold-out="!stockLimit\(current\)" @buy="buy\(current, qty\)" @cart="add\(current, qty, true\)"/)
  assert.match(source,/if\(openCart\)await router\.push\(\{path:'\/',query:\{page:'장바구니'\}\}\)/)
})

test('주문서는 모의 결제수단을 함께 보내고 재고가 모자라면 결제 버튼을 막는다',()=>{
  const source=readFileSync(new URL('../src/views/BeautyShop.vue', import.meta.url),'utf8')
  assert.match(source,/method:payMethod\.value/)
  assert.match(source,/:disabled="busy\|\|savingAddress\|\|placing\|\|!validDelivery\|\|stockShort"/)
  const {descriptor}=parse(source,{filename:'BeautyShop.vue'})
  const {bindings}=compileScript(descriptor,{id:'beauty-shop'})
  for(const name of ['stockLimit','stockShort','payMethods','payMethod']) assert.ok(Object.hasOwn(bindings,name),name)
})

test('피킹이 시작된 주문은 취소 버튼 대신 1:1 문의를 안내한다', async t => {
  const { canCancel } = await import('../src/services/account.js')
  assert.equal(canCancel({ stage: 1, cancellable: true }), true)
  assert.equal(canCancel({ stage: 1, cancellable: false }), false)
  // 이 값을 아직 보내지 않는 이전 서버에서는 지금처럼 상품 준비 중까지 취소할 수 있다.
  assert.deepEqual([0, 1, 2, 3].map(stage => canCancel({ stage })), [true, true, false, false])

  const server = await createServer({ configFile: false, plugins: [vue()], optimizeDeps: { noDiscovery: true },
    server: { middlewareMode: true, watch: null, ws: false } })
  t.after(() => server.close())
  const { default: OrderDetail } = await server.ssrLoadModule('/src/views/OrderDetail.vue')
  const render = values => renderToString(createSSRApp(OrderDetail, { account: { reviews: [] }, order: {
    id: 7, date: '2026-12-30T05:00:00', amount: 1000, items: {}, prices: {}, claim: null, cancelled: false, ...values } }))
  const cancel = />주문 취소</, ask = />1:1 문의하기</
  const shown = async values => { const html = await render(values); return [cancel.test(html), ask.test(html)] }
  assert.deepEqual(await shown({ stage: 0, cancellable: true }), [true, false])
  assert.deepEqual(await shown({ stage: 1, cancellable: false }), [false, true])
  assert.deepEqual(await shown({ stage: 2, cancellable: false }), [false, false])
  assert.deepEqual(await shown({ stage: 0, cancellable: false, cancelled: true }), [false, false])
  assert.match(await render({ stage: 3, cancellable: false }), /반품 신청/)
})

test('주문과 클레임 상태를 구분한다',()=>{
  assert.equal(orderStatus({stage:3}),'배송 완료')
  assert.equal(orderStatus({stage:3,claim:'교환 신청'}),'교환 신청')
  assert.equal(orderStatus({cancelled:true}),'취소 완료')
})

import {orderLabel,shortTitle} from '../src/services/account.js'
import {regionalStores,nearest} from '../src/services/regions.js'

test('주문번호는 한국 시각과 ID를 유지하며 긴 제목은 20자로 자른다',()=>{
  assert.deepEqual(orderLabel({date:'2026-12-21T15:01:02',id:4}),
    {day:'2026.12.22',number:'20261222000102-000004'})
  assert.equal(shortTitle('12345678901234567890가',4),'12345678901234567890... 외 3건')
  assert.equal(shortTitle('크림',1),'크림')
})

test('8개 권역에 모든 매장이 한 번씩만 포함되고 가까운 매장 ID를 돌려준다',()=>{
  installStores(STORE_ROWS)
  const areas=Object.values(regionalStores)
  assert.deepEqual(Object.keys(regionalStores),['서울','인천','경기','강원','충청','전라','경상','제주'])
  assert.ok(regionalStores['경기'].every(store=>store.city.endsWith('시')))
  assert.equal(areas.flat().length,STORE_ROWS.length)
  assert.equal(new Set(areas.flat().map(s=>s.i)).size,STORE_ROWS.length)
  assert.equal(nearest(37.5408,126.8380),'ST-MA01')
  assert.equal(nearest(0,0),null)
})

test('최신 온라인 재고는 중복을 빼고 100개씩 나눠 받고, 실패한 묶음만 빠진다', async () => {
  const urls = []
  let active = 0, peak = 0
  const original = globalThis.fetch
  globalThis.fetch = async url => {
    urls.push(url)
    active++; peak = Math.max(peak, active)
    await new Promise(resolve => setTimeout(resolve, 5))
    active--
    const ids = url.split('=')[1].split(',').map(Number)
    // 두 번째 묶음(101~200)은 실패시킨다.
    if (ids[0] === 101) return { ok: false, json: async () => ({}) }
    return { ok: true, json: async () => ({ data: Object.fromEntries(ids.map(id => [String(id), id % 7])) }) }
  }
  try {
    const result = await fetchStock([...Array.from({ length: 450 }, (_, i) => i + 1), 5, '5', 0, 'x'])
    assert.equal(urls.length, 5)
    assert.ok(urls.every(url => url.split('=')[1].split(',').length <= 100))
    assert.ok(peak <= 3, `동시 요청 ${peak}개`)
    assert.equal(result[1], 1)
    assert.equal(result[450], 450 % 7)
    assert.equal(101 in result || 200 in result, false)
    assert.equal(Object.keys(result).length, 350)
    assert.deepEqual(await fetchStock([]), {})
    globalThis.fetch = async () => { throw new Error('offline') }
    assert.deepEqual(await fetchStock([1]), {})
  } finally { globalThis.fetch = original }
})

test('재고 응답은 상품별 가장 최근 요청에서 온 것만 반영한다', () => {
  const tracker = createStockTracker()
  const stocks = {}
  const before = tracker.begin([1, 2])   // 주문 전 일괄 조회
  const detail = tracker.begin([1])      // 이후 상세 조회
  const after = tracker.begin(['1', 3])  // 주문 후 일괄 조회
  tracker.apply(stocks, after, { 1: 8, 3: 4 })
  tracker.apply(stocks, detail, { 1: 9 })            // 늦게 온 상세 응답은 무시
  tracker.apply(stocks, before, { 1: 10, 2: 5, 7: 1 }) // 1은 무시, 겹치지 않은 2는 반영, 요청 안 한 7은 무시
  assert.deepEqual(stocks, { 1: 8, 2: 5, 3: 4 })
})

test('쇼핑몰은 주문·취소·장바구니 열기 때 최신 재고를 다시 받는다', () => {
  const source = readFileSync(new URL('../src/views/BeautyShop.vue', import.meta.url), 'utf8')
  assert.match(source, /refreshStock\(ordered\)/)
  assert.match(source, /if\(path!=='claim'\|\|error\.value\)return/)
  assert.match(source, /@action="accountAction"/)
  // 장바구니↔주문서 이동과 주문 대상 변경도 감지하도록 화면 이름과 상품 ID를 함께 감시한다.
  assert.match(source, /panel\.value\+'\|'\+Object\.keys\(quantities\.value\)\.join\(','\)/)
  assert.match(source, /watch\(stockView,view=>\{\s*if\(view\)refreshStock/)
  // 상세 조회와 일괄 조회가 같은 요청 순번을 쓴다.
  assert.equal(source.match(/stockTracker\.begin\(/g).length, 2)
  // 좋아요가 stats를 덮어써도 재고는 따로 둔 stocks를 본다.
  assert.match(source, /const stockLimit=p=>buyLimit\(Number\.isInteger\(stocks\.value\[p\.id\]\)/)
})

test('근처 매장 동작은 매장 코드로 연결하고 등록 전 임의 매장을 관심 매장으로 보이지 않는다', () => {
  const source = readFileSync(new URL('../src/views/BeautyShop.vue', import.meta.url), 'utf8')
  assert.match(source, /v-if="b\.code" type="button" class="acBtn" @click="showNearbyStore\(b\)">매장 위치 확인/)
  assert.match(source, /v-if="b\.code" type="button" class="acBtn registerStore"[^>]*@click="confirmStore\(b\.code\)">관심매장으로 등록/)
  assert.match(source, /const storeConfirmed = saved\('storeConfirmed', false\)/)
  assert.doesNotMatch(source, /branches\[0\]\?\.i/)
  assert.match(source, /@click="openStorePage">엄니도영 매장/)
})

test('지도는 내 위치를 표시하고 재확인 때 해당 핀으로 이동하며 휠 확대를 허용한다', () => {
  const map = readFileSync(new URL('../src/components/StoreLocationMap.vue', import.meta.url), 'utf8')
  const shop = readFileSync(new URL('../src/views/BeautyShop.vue', import.meta.url), 'utf8')
  assert.match(map, /storeMapUserLabel[^>]*>내 위치/)
  assert.match(map, /scrollWheelZoom: true/)
  assert.match(map, /props\.focusTarget === 'user' \? userMarker : storeMarker/)
  assert.match(shop, /mapFocusTarget\.value = 'user'\s+mapFocusRequest\.value\+\+/)
  assert.match(shop, /@click="openStoreLocationMap">매장 위치 찾기/)
})

test('상품 상세는 저장된 관심 매장을 재고 표시와 지도 이동에 사용한다', () => {
  const source = readFileSync(new URL('../src/views/BeautyShop.vue', import.meta.url), 'utf8')
  assert.match(source, /const myStoreStock = useStockRequest\(\(\) => preferredStore\.value && panel\.value === '상품 상세'/)
  assert.match(source, /preferredStore \? preferredStore\.name \+ ' · ' \+ myStoreLabel : '관심 매장을 확인하고 재고 보기'/)
  assert.doesNotMatch(source, /confirmedStore/)
})

test('답변 시각은 UTC DB 값을 한국 날짜로 표시한다', () => {
  assert.equal(koreaDay('2026-12-21T16:30:00'), '2026.12.22')
  assert.equal(koreaDay('2026-12-21T01:00:00Z'), '2026.12.21')
})

test('보완 전인 랭킹·신상품·세일·뷰티 추천 메뉴는 닫혀 있고 다시 열기 쉽게 한 곳에서 관리한다', async () => {
  const { pausedMenus, campaigns } = await import('../src/services/catalog.js')
  assert.deepEqual([...pausedMenus], ['랭킹', '신상품', '세일', '뷰티 추천'])
  // 세일 배너는 메뉴가 닫혀 있는 동안 보이지 않는다.
  assert.equal(campaigns.some(c => c[5] === '세일'), false)
  assert.ok(campaigns.length >= 1)
  const source = readFileSync(new URL('../src/views/BeautyShop.vue', import.meta.url), 'utf8')
  assert.match(source, /v-for="name in listMenus"/)
  assert.match(source, /v-if="!pausedMenus\.has\('뷰티 추천'\)" class="lucky"/)
  assert.match(source, /if\(pausedMenus\.has\('뷰티 추천'\)\) return/)
  // 예전 주소로 들어와도 닫힌 화면을 열지 않고 돌려보낸다.
  assert.match(source, /if\(pausedMenus\.has\(params\.list\) \|\| pausedMenus\.has\(params\.page\)\)\{\s*router\.replace/)
  // 빈 장바구니의 '인기 상품 보기'는 랭킹이 열려 있을 때만 보인다(제품 둘러보기와 같은 곳으로 가는 중복 버튼 방지).
  assert.match(source, /<button v-if="!pausedMenus\.has\('랭킹'\)" class="acBtn" @click="browse\('랭킹'\)">인기 상품 보기<\/button>/)
  assert.equal(source.match(/browse\('랭킹'\)/g).length, 1)
})

test('상품 평점은 만족도를 5점 별점으로 바꾸고 값이 없으면 숨긴다', async () => {
  const { ratingScore } = await import('../src/services/catalog.js')
  assert.equal(ratingScore({ rating: 92 }), 4.6)
  assert.equal(ratingScore({ rating: 100 }), 5)
  assert.equal(ratingScore({ rating: 40 }), 2)
  assert.equal(ratingScore({ rating: null }), null)
  assert.equal(ratingScore({}), null)
  assert.equal(ratingScore({ rating: 0 }), null)
})

test('수집 리뷰 수가 잘린 상품은 999+로, 나머지는 실제 수로 보여준다', async () => {
  const { reviewCount } = await import('../src/services/catalog.js')
  assert.equal(reviewCount({ reviews: 1000, reviews_capped: true }), '999+')
  assert.equal(reviewCount({ reviews: 1234, reviews_capped: false }), '1,234')
  // 배포 전환 중 이전 백엔드 응답에는 reviews_capped가 없다.
  assert.equal(reviewCount({ reviews: 12 }), '12')
  assert.equal(reviewCount(null), '0')
})

test('리뷰 쓰기는 배송 완료되고 신청이 없으며 아직 리뷰가 없는 주문만 찾는다', async () => {
  const { reviewableOrder } = await import('../src/services/account.js')
  const order = (id, extra) => ({ id, stage: 3, items: { 7: 1 }, ...extra })
  assert.equal(reviewableOrder([order(1)], [], 7), 1)
  assert.equal(reviewableOrder([order(1)], [], 8), null)
  assert.equal(reviewableOrder([order(1, { stage: 2 })], [], 7), null)
  assert.equal(reviewableOrder([order(1, { cancelled: true })], [], 7), null)
  assert.equal(reviewableOrder([order(1, { claim: '반품 신청' })], [], 7), null)
  assert.equal(reviewableOrder([order(2), order(1)], [{ order: 2, id: 7 }], 7), 1)
  assert.equal(reviewableOrder([order(1)], [{ order: 1, id: 7 }], 7), null)
})

test('리뷰를 쓸 수 없으면 실제 이유를 알려준다', async () => {
  const { reviewBlockedReason: reason } = await import('../src/services/account.js')
  const order = (id, extra) => ({ id, stage: 3, items: { 7: 1 }, ...extra })
  assert.equal(reason([], [], 7), '구매 이력이 없습니다.')
  assert.match(reason([order(1, { stage: 1 })], [], 7), /배송이 완료되면/)
  assert.equal(reason([order(1, { stage: 0, cancelled: true })], [], 7), '구매 이력이 없습니다.')
  for (const claim of ['반품 신청', '교환 완료', '반품 거절']) assert.match(reason([order(1, { claim })], [], 7), /반품·교환을 신청한/)
  // 다른 상품의 신청은 상관없고, 배송을 기다리는 주문이 있으면 배송 완료 안내를 한다.
  assert.equal(reason([order(1, { claim: '반품 신청' })], [], 8), '구매 이력이 없습니다.')
  assert.match(reason([order(2, { stage: 1 }), order(1, { claim: '반품 신청' })], [], 7), /배송이 완료되면/)
  assert.match(reason([order(1)], [{ order: 1, id: 7 }], 7), /이미 리뷰를/)
})

test('신규 가입과 비밀번호 변경은 영문·특수문자를 포함한 8자 이상을 받는다', async () => {
  const { validNewPassword } = await import('../src/services/password.js')
  assert.equal(validNewPassword('Abc!1234'), true)
  assert.equal(validNewPassword('Abc!123'), false)
  assert.equal(validNewPassword('Abcdefgh'), false)
  assert.equal(validNewPassword('1234567!'), false)
  assert.equal(validNewPassword('Abc한글1234'), false)
})

test('상품 상세는 상세 집계를 표시하고 회원 리뷰 영역은 목록 API의 전체 수를 쓴다', () => {
  const shop = readFileSync(new URL('../src/views/BeautyShop.vue', import.meta.url), 'utf8')
  assert.match(shop, /reviewCount\(stats\[current\.id\]\|\|current\)/)
  assert.match(shop, /<ProductReviews [^>]*:product="current"/)
  const reviews = readFileSync(new URL('../src/components/ProductReviews.vue', import.meta.url), 'utf8')
  assert.doesNotMatch(reviews, /product\.reviews/)
  assert.match(reviews, /total\.value = data\.total/)
})

test('혜택 배지는 쿠폰·증정만 보이고 세일·오늘드림과 주문에 반영되지 않는 1+1·무배는 표시하지 않는다', async () => {
  const { benefitBadges } = await import('../src/services/catalog.js')
  assert.deepEqual(benefitBadges({ flags: '세일,쿠폰,증정,오늘드림' }), ['쿠폰', '증정'])
  assert.deepEqual(benefitBadges({ flags: '세일, 오늘드림' }), [])
  assert.deepEqual(benefitBadges({ flags: null }), [])
  assert.deepEqual(benefitBadges({ flags: '1+1,증정,오늘드림' }), ['증정'])
  assert.deepEqual(benefitBadges({ flags: '쿠폰,무배' }), ['쿠폰'])
})

test('상품 리뷰·Q&A는 10건씩 받아 중복 없이 이어 붙이고 실패하면 서버 메시지를 넘긴다', async () => {
  const { fetchBoard, appendBoard } = await import('../src/services/product_board.js')
  const urls = []
  const original = globalThis.fetch
  globalThis.fetch = async url => { urls.push(url); return { ok: true, json: async () => ({ data: { total: 0, items: [] } }) } }
  try {
    await fetchBoard('reviews', 7)
    await fetchBoard('questions', 7, 10)
    globalThis.fetch = async () => ({ ok: false, json: async () => ({ error: { message: '잘못된 요청' } }) })
    await assert.rejects(fetchBoard('reviews', 7), /잘못된 요청/)
  } finally { globalThis.fetch = original }
  assert.deepEqual(urls, ['/api/v1/user/products/7/reviews?limit=10&offset=0', '/api/v1/user/products/7/questions?limit=10&offset=10'])
  assert.deepEqual(appendBoard([{ id: 3 }, { id: 2 }], [{ id: 2 }, { id: 1 }], q => q.id).map(q => q.id), [3, 2, 1])
})

test('상품 Q&A 작성은 공개 여부를 고를 수 있고 기본은 비공개이며, 상세의 질문하기는 상품을 미리 고른다', () => {
  const page = readFileSync(new URL('../src/views/MyPage.vue', import.meta.url), 'utf8')
  assert.match(page, /const isPublic=ref\(false\)/)
  assert.match(page, /public:topic\.value&&isPublic\.value/)
  assert.match(page, /<label v-if="topic" class="publicChoice"><input type="checkbox" v-model="isPublic">/)
  assert.match(page, /const product = ref\(props\.askProduct && byId\[props\.askProduct\]/)
  // 등록에 성공하면(문의 수 증가) 공개 선택을 비공개로 되돌린다.
  assert.match(page, /if\(n>old\)isPublic\.value=false/)
  assert.match(page, /이메일 아이디를 최대 두 글자까지 표시합니다/)
  const reviews = readFileSync(new URL('../src/components/ProductReviews.vue', import.meta.url), 'utf8')
  // 리뷰는 공개용 리뷰 번호로 구분한다.
  assert.match(reviews, /appendBoard\(items\.value, data\.items, r => r\.id\)/)
  assert.match(reviews, /:key="r\.id"/)
  const shop = readFileSync(new URL('../src/views/BeautyShop.vue', import.meta.url), 'utf8')
  assert.match(shop, /<ProductReviews :key="'reviews-'\+current\.id"/)
  assert.match(shop, /<ProductQuestions :key="'questions-'\+current\.id" :product="current" @ask="askAbout\(current\)"/)
  assert.match(shop, /query:\{page:'상품 Q&A 내역',id:p\.id,ask:'1'\}/)
})

test('상품 고시는 출처와 관계없이 등록된 내용을 표시하고 안내 접두어는 생략한다', async () => {
  const { createSSRApp } = await import('vue')
  const { renderToString } = await import('vue/server-renderer')
  const source = readFileSync(new URL('../src/components/ProductDisclosure.vue', import.meta.url), 'utf8')
  const { descriptor } = parse(source, { filename: 'ProductDisclosure.vue' })
  const { content } = compileScript(descriptor, { id: 'disclosure', inlineTemplate: true, templateOptions: { ssr: true, ssrCssVars: [] } })
  const file = new URL('./.disclosure_test.mjs', import.meta.url)
  writeFileSync(file, content)
  try {
    const { default: component } = await import(file)
    const render = info => renderToString(createSSRApp(component, { info, state: 'ready' }))
    for (const info of [{ ingredients: '정제수', is_example: true }, { ingredients: '정제수' }]) {
      const html = await render(info)
      assert.doesNotMatch(html, /화면용 예시 정보/)
      assert.match(html, /정제수/)
    }
    const entered = await render({ ingredients: '정제수', is_example: false })
    assert.doesNotMatch(entered, /화면용 예시 정보/)
    assert.match(entered, /정제수/)
  } finally {
    rmSync(file)
  }
})
