import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { compileScript, parse } from 'vue/compiler-sfc'
import { categories, products, byId, storeList, storeRegions, gyeonggiCities, quantity, nearestStores, installCatalog, rememberProducts, buyLimit, fetchStock, createStockTracker } from '../src/stores/services/catalog.js'
import {orderStatus, koreaDay} from '../src/stores/services/account.js'
import {storeDisplayName} from '../src/stores/services/store_stock.js'

test('쇼핑몰 초기 화면에 필요한 메뉴와 상품 필터 상태가 선언되어 있다', () => {
  const source = readFileSync(new URL('../src/stores/views/BeautyShop.vue', import.meta.url), 'utf8')
  const { descriptor } = parse(source, { filename: 'BeautyShop.vue' })
  const { bindings } = compileScript(descriptor, { id: 'beauty-shop' })
  for (const name of ['menuOpen', 'hasTool', 'selectedBrands', 'expandedBrands', 'topVisible']) {
    assert.ok(Object.hasOwn(bindings, name), `${name} 선언이 필요합니다.`)
  }
})

test('매장 표시 이름에서 주소와 일치하는 건물번호 표기만 제거한다', () => {
  assert.equal(storeDisplayName({name: '올리브영 상계2동 · 65', address: '서울특별시 노원구 상계로 65'}), '올리브영 상계2동')
  assert.equal(storeDisplayName({name: '올리브영 천곡동 · 113-4', address: '강원특별자치도 동해시 한섬로 113-4'}), '올리브영 천곡동')
  assert.equal(storeDisplayName({name: '올리브영 화곡역점', address: '서울특별시 강서구 화곡로 65'}), '올리브영 화곡역점')
  assert.equal(storeDisplayName({name: '올리브영 상계2동 · 65', address: '서울특별시 노원구 상계로 165'}), '올리브영 상계2동 · 65')
  assert.equal(storeDisplayName({name: '올리브영 상계2동 · 65', address: null}), '올리브영 상계2동 · 65')
})

test('매장 1,360곳은 서로 다른 ST 코드로 조회하고 수량은 새로 조회해도 같다',()=>{
  assert.equal(storeList.length,1360)
  assert.equal(new Set(storeList.map(b=>b.i)).size,1360)
  assert.equal(storeList[0].code,'ST-01')
  for(const {i,code} of storeList){
    assert.ok(code.startsWith('ST-'))
    const n=quantity(96,i)
    assert.ok(Number.isInteger(n) && n>=0 && n<=30)
    assert.equal(quantity(96,i),n)
  }
})

test('모든 매장은 8개 지역에 속하고 대표 매장은 올바른 지역에서 조회된다', () => {
  assert.equal(storeRegions.length, 8)
  assert.deepEqual(new Set(storeList.map(b => b.region)), new Set(storeRegions))
  assert.deepEqual(storeList.slice(0, 4).map(b => b.region), ['서울', '전라', '강원', '제주'])
  assert.ok(storeList.filter(b => b.name.startsWith('인천 ')).every(b => b.region === '인천' && !b.city))
  assert.ok(gyeonggiCities.includes('수원시'))
  assert.ok(storeList.filter(b => b.region === '경기').every(b => gyeonggiCities.includes(b.city)))
})

test('가까운 매장 추천은 품절 매장을 제외하고 직선거리순으로 최대 세 곳을 반환한다', () => {
  const origin = storeList[0]
  assert.equal(quantity(16, origin.i), 0)
  const nearby = nearestStores(origin, 16)
  assert.equal(nearby.length, 3)
  assert.ok(nearby.every(b => b.i !== origin.i && b.stock === quantity(16, b.i) && b.stock > 0))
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

test('온라인 재고로 구매 가능 수량을 정하고 재고를 모르면 기존 최대 20개를 쓴다',()=>{
  assert.equal(buyLimit({stock:0}),0)
  assert.equal(buyLimit({stock:3}),3)
  assert.equal(buyLimit({stock:500}),20)
  assert.equal(buyLimit({}),20)
  assert.equal(buyLimit(undefined),20)
})

test('품절 상품은 주문 메뉴 대신 비활성 품절 버튼을 보여준다',()=>{
  const source=readFileSync(new URL('../src/stores/components/BuyChoice.vue', import.meta.url),'utf8')
  assert.match(source,/v-if="soldOut" class="buyNow" disabled>품절</)
  assert.match(source,/v-if="open && !soldOut"/)
})

test('주문서는 모의 결제수단을 함께 보내고 재고가 모자라면 결제 버튼을 막는다',()=>{
  const source=readFileSync(new URL('../src/stores/views/BeautyShop.vue', import.meta.url),'utf8')
  assert.match(source,/method:payMethod\.value/)
  assert.match(source,/:disabled="busy\|\|!validDelivery\|\|stockShort"/)
  const {descriptor}=parse(source,{filename:'BeautyShop.vue'})
  const {bindings}=compileScript(descriptor,{id:'beauty-shop'})
  for(const name of ['stockLimit','stockShort','payMethods','payMethod']) assert.ok(Object.hasOwn(bindings,name),name)
})

test('주문과 클레임 상태를 구분한다',()=>{
  assert.equal(orderStatus({stage:3}),'배송 완료')
  assert.equal(orderStatus({stage:3,claim:'교환 신청'}),'교환 신청')
  assert.equal(orderStatus({cancelled:true}),'취소 완료')
})

import {orderLabel,shortTitle} from '../src/stores/services/account.js'
import {regionalStores,nearest} from '../src/stores/services/regions.js'

test('주문번호는 한국 시각과 ID를 유지하며 긴 제목은 20자로 자른다',()=>{
  assert.deepEqual(orderLabel({date:'2026-12-21T15:01:02',id:4}),
    {day:'2026.12.22',number:'20261222000102-000004'})
  assert.equal(shortTitle('12345678901234567890가',4),'12345678901234567890... 외 3건')
  assert.equal(shortTitle('크림',1),'크림')
})

test('8개 권역에 모든 매장이 한 번씩만 포함된다',()=>{
  const areas=Object.values(regionalStores)
  assert.deepEqual(Object.keys(regionalStores),['서울','인천','경기','강원','충청','전라','경상','제주'])
  assert.ok(regionalStores['경기'].every(store=>store.city.endsWith('시')))
  assert.equal(areas.flat().length,1360)
  assert.equal(new Set(areas.flat().map(s=>s.i)).size,1360)
  assert.equal(nearest(37.53752,127.07915),1)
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
  const source = readFileSync(new URL('../src/stores/views/BeautyShop.vue', import.meta.url), 'utf8')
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

test('답변 시각은 UTC DB 값을 한국 날짜로 표시한다', () => {
  assert.equal(koreaDay('2026-12-21T16:30:00'), '2026.12.22')
  assert.equal(koreaDay('2026-12-21T01:00:00Z'), '2026.12.21')
})

test('보완 전인 랭킹·신상품·세일·뷰티 추천 메뉴는 닫혀 있고 다시 열기 쉽게 한 곳에서 관리한다', async () => {
  const { pausedMenus, campaigns } = await import('../src/stores/services/catalog.js')
  assert.deepEqual([...pausedMenus], ['랭킹', '신상품', '세일', '뷰티 추천'])
  // 세일 배너는 메뉴가 닫혀 있는 동안 보이지 않는다.
  assert.equal(campaigns.some(c => c[5] === '세일'), false)
  assert.ok(campaigns.length >= 1)
  const source = readFileSync(new URL('../src/stores/views/BeautyShop.vue', import.meta.url), 'utf8')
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
  const { ratingScore } = await import('../src/stores/services/catalog.js')
  assert.equal(ratingScore({ rating: 92 }), 4.6)
  assert.equal(ratingScore({ rating: 100 }), 5)
  assert.equal(ratingScore({ rating: 40 }), 2)
  assert.equal(ratingScore({ rating: null }), null)
  assert.equal(ratingScore({}), null)
  assert.equal(ratingScore({ rating: 0 }), null)
})

test('혜택 배지는 쿠폰·증정만 보이고 세일·오늘드림은 표시하지 않는다', async () => {
  const { benefitBadges } = await import('../src/stores/services/catalog.js')
  assert.deepEqual(benefitBadges({ flags: '세일,쿠폰,증정,오늘드림' }), ['쿠폰', '증정'])
  assert.deepEqual(benefitBadges({ flags: '세일, 오늘드림' }), [])
  assert.deepEqual(benefitBadges({ flags: null }), [])
})

test('상품 리뷰·Q&A는 10건씩 받아 중복 없이 이어 붙이고 실패하면 서버 메시지를 넘긴다', async () => {
  const { fetchBoard, appendBoard } = await import('../src/stores/services/product_board.js')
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
  const page = readFileSync(new URL('../src/stores/views/MyPage.vue', import.meta.url), 'utf8')
  assert.match(page, /const isPublic=ref\(false\)/)
  assert.match(page, /public:topic\.value&&isPublic\.value/)
  assert.match(page, /<label v-if="topic" class="publicChoice"><input type="checkbox" v-model="isPublic">/)
  assert.match(page, /const product = ref\(props\.askProduct && byId\[props\.askProduct\]/)
  // 등록에 성공하면(문의 수 증가) 공개 선택을 비공개로 되돌린다.
  assert.match(page, /if\(n>old\)isPublic\.value=false/)
  assert.match(page, /이메일 아이디를 최대 두 글자까지 표시합니다/)
  const reviews = readFileSync(new URL('../src/stores/components/ProductReviews.vue', import.meta.url), 'utf8')
  // 리뷰는 공개용 리뷰 번호로 구분한다.
  assert.match(reviews, /appendBoard\(items\.value, data\.items, r => r\.id\)/)
  assert.match(reviews, /:key="r\.id"/)
  const shop = readFileSync(new URL('../src/stores/views/BeautyShop.vue', import.meta.url), 'utf8')
  assert.match(shop, /<ProductReviews :key="'reviews-'\+current\.id"/)
  assert.match(shop, /<ProductQuestions :key="'questions-'\+current\.id" :product="current" @ask="askAbout\(current\)"/)
  assert.match(shop, /query:\{page:'상품 Q&A 내역',id:p\.id,ask:'1'\}/)
})
