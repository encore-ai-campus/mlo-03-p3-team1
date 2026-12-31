import { reactive, ref, shallowReactive } from 'vue'
import { storeDisplayName, storeLocation } from './store_stock.js'
import { shopBanners } from './banner_catalog.js'
import { shopName } from './shop_name.js'

export const storeRegions = ['서울', '인천', '경기', '강원', '충청', '전라', '경상', '제주']

// 쇼핑몰 매장은 DB 오프라인 매장(warehouse)이다. /api/v1/user/store-stock/stores로 한 번 받아 아래 값을 채운다.
// 매장 ID(i)는 DB 거점 ID(warehouse_id, 예: ST-MA0101...)이고, 관심·선호 매장과 재입고 알림이 같은 ID를 쓴다.
export const storeList = reactive([])
export const stores = reactive({})
export const gyeonggiCities = reactive([])
export const regionalStores = reactive(Object.fromEntries(storeRegions.map(region => [region, []])))
export const storesReady = ref(false)

export function installStores(rows) {
  const list = rows.map(row => ({
    ...row, ...storeLocation(row), i: row.code, name: storeDisplayName(row),
    lat: Number(row.lat), lon: Number(row.lon),  // API는 DECIMAL 좌표를 문자열로 보낸다.
  })).sort((a, b) => a.code.localeCompare(b.code, 'en'))
  storeList.splice(0, storeList.length, ...list)
  for (const id of Object.keys(stores)) delete stores[id]
  for (const store of list) stores[store.i] = store.name
  gyeonggiCities.splice(0, gyeonggiCities.length,
    ...[...new Set(list.filter(store => store.city).map(store => store.city))].sort((a, b) => a.localeCompare(b, 'ko')))
  for (const region of storeRegions) regionalStores[region] = list.filter(store => store.region === region)
  storesReady.value = true
}

let storeRequest = null
// 매장 목록을 한 번만 받는다. 실패하면 다음 호출 때 다시 요청한다.
export function loadStores() {
  storeRequest ??= fetch('/api/v1/user/store-stock/stores', {cache: 'no-store', signal: AbortSignal.timeout(15000)})
    .then(response => {
      if (!response.ok) throw new Error('매장 목록을 불러오지 못했습니다.')
      return response.json()
    })
    .then(result => installStores(result.data))
    .catch(error => {
      storeRequest = null
      throw error
    })
  return storeRequest
}

// 만족도(0~100%)를 5점 만점 별점으로 바꾼다. 값이 없으면 null이라 화면에서 숨긴다.
export function ratingScore(product) {
  const pct = Number(product?.rating)
  return product?.rating != null && Number.isFinite(pct) && pct > 0 ? Math.round(pct / 2) / 10 : null
}

// 리뷰 수 표시. 수집한 리뷰 수가 999에서 잘린 상품은 정확한 수를 알 수 없어 "999+"로 보여 준다.
export function reviewCount(info) {
  return info?.reviews_capped ? '999+' : Number(info?.reviews || 0).toLocaleString('ko-KR')
}

// 배송비 규칙. 주문 금액은 서버(member_repository.checkout)도 같은 값으로 검증한다.
export const FREE_SHIPPING_MIN = 30000
export const SHIPPING_FEE = 3000
export const shippingFee = total => total >= FREE_SHIPPING_MIN ? 0 : SHIPPING_FEE

// 상품 혜택 배지. 세일은 할인율로 이미 보이고, 오늘드림은 이 쇼핑몰에 없는 배송 서비스라 표시하지 않는다.
// 1+1·무배는 이 쇼핑몰의 결제 금액·배송비·출고 수량에 반영되지 않으므로, 주문 처리에 적용하기 전까지 표시하지 않는다.
const BENEFIT_BADGES = ['쿠폰', '증정']
export function benefitBadges(product) {
  const flags = (product?.flags || '').split(',').map(flag => flag.trim())
  return BENEFIT_BADGES.filter(badge => flags.includes(badge))
}

// 온라인 재고(중앙·지역 물류센터 재고 합계)로 한 번에 주문할 수 있는 최대 수량. 품절이면 0이다.
// 배포 전환 중 이전 백엔드가 재고를 보내지 않으면 기존처럼 상품별 최대 20개까지 허용한다.
export function buyLimit(product) {
  return Number.isInteger(product?.stock) ? Math.min(20, Math.max(0, product.stock)) : 20
}

// 최신 온라인 재고 일괄 조회. API는 요청당 상품 100개까지 받으므로 100개씩 나눠 최대 3개 요청만 동시에 보낸다.
const STOCK_BATCH = 100
const STOCK_CONCURRENCY = 3

async function fetchStockBatch(ids) {
  try {
    const response = await fetch('/api/v1/user/products/stock?ids=' + ids.join(','), {
      cache: 'no-store', signal: AbortSignal.timeout(15000),
    })
    if (!response.ok) return {}
    const data = (await response.json()).data || {}
    return Object.fromEntries(Object.entries(data).map(([id, stock]) => [Number(id), stock])
      .filter(([, stock]) => Number.isInteger(stock)))
  } catch {
    return {}
  }
}

// 상품 ID별 최신 재고를 받아 합친다. 실패한 묶음의 상품은 결과에서 빠지므로 화면은 기존 표시를 유지한다.
export async function fetchStock(ids) {
  const unique = [...new Set(ids.map(Number))].filter(id => Number.isInteger(id) && id > 0)
  const batches = []
  for (let i = 0; i < unique.length; i += STOCK_BATCH) batches.push(unique.slice(i, i + STOCK_BATCH))
  const result = {}
  let next = 0
  async function worker() {
    while (next < batches.length) Object.assign(result, await fetchStockBatch(batches[next++]))
  }
  await Promise.all(Array.from({length: Math.min(STOCK_CONCURRENCY, batches.length)}, worker))
  return result
}

// 상품별 재고 요청 순번. 상세 조회와 일괄 조회가 함께 쓴다.
// 응답은 그 상품의 가장 최근 요청에서 온 것일 때만 반영해, 늦게 도착한 이전 응답이 최신 재고를 덮어쓰지 않게 한다.
export function createStockTracker() {
  const latest = new Map()
  let sequence = 0
  return {
    begin(ids) {
      const ticket = {sequence: ++sequence, ids: new Set(ids.map(Number))}
      for (const id of ticket.ids) latest.set(id, ticket.sequence)
      return ticket
    },
    apply(target, ticket, results) {
      for (const [key, stock] of Object.entries(results)) {
        const id = Number(key)
        if (ticket.ids.has(id) && latest.get(id) === ticket.sequence) target[id] = stock
      }
    },
  }
}

export function nearestStores({lat, lon}) {
  return closestStores({lat, lon}, storeList)
}

export function closestStores({lat, lon}, branches, getStock = () => null) {
  const radians = Math.PI / 180
  return branches.map(store => {
    const stock = getStock(store)
    const latHalf = Math.sin((store.lat - lat) * radians / 2)
    const lonHalf = Math.sin((store.lon - lon) * radians / 2)
    const arc = latHalf ** 2 + Math.cos(lat * radians) * Math.cos(store.lat * radians) * lonHalf ** 2
    const distance = 6371 * 2 * Math.asin(Math.sqrt(Math.min(1, arc)))
    return {...store, stock, distance}
  }).filter(store => store.stock !== 0)
    .sort((a, b) => a.distance - b.distance || a.code.localeCompare(b.code, 'en', {numeric: true}))
    .slice(0, 3)
}
// 기능을 보완하기 전까지 잠시 닫아 둔 메뉴. 화면에서 숨기고, 예전 주소로 들어와도 열리지 않는다.
// 다시 열려면 이 목록에서 이름만 빼면 된다. (목록 화면: 랭킹·신상품·세일, 추천: 뷰티 추천)
export const pausedMenus = new Set(['랭킹', '신상품', '세일', '뷰티 추천'])

// 홈 배너. 마지막 값이 닫힌 메뉴(세일)인 배너는 그 메뉴를 다시 열 때까지 보이지 않는다.
export const campaigns = shopBanners.map(banner => [banner.style, banner.kicker, banner.heading,
  banner.subtitle || banner.name, banner.description, banner.id])
export const products = shallowReactive([])
export const categories = shallowReactive([])
export const catalogComplete = ref(false)
export const byId = Object.create(null)
const normalize = s => s.toLowerCase().replaceAll(' ', '')

const children = new Map()

// 쇼핑몰 서버의 상품 이미지 폴더와 원본 자료의 이미지 서버를 허용한다.
const productImageUrl = /^https:\/\/(www\.omni\.o-r\.kr\/product-images|image\.oliveyoung\.co\.kr)\//

export function productDisplay(p) {
  const imageSrc = p.image && productImageUrl.test(p.image) ? encodeURI(p.image) : null
  const backgroundImage = imageSrc ? 'url("' + imageSrc + '")' : 'none'
  return {
    imageSrc,
    name: shopName(p.name),
    brand: shopName(p.brand),
    sale: p.list ? Math.max(0, Math.round(100*(1-p.price/p.list))) : 0,
    photo:{backgroundImage,backgroundSize:'contain',backgroundPosition:'center',backgroundRepeat:'no-repeat'},
  }
}

// 서버 상품 행과 진열 분류(분류 ID → 진열 순위)로 화면용 상품 객체를 만든다. 모르는 분류의 상품은 null.
function buildProduct(p, positions) {
  const primary = children.get(p.category)
  if (!primary) return null
  positions = new Map(positions)
  if (!positions.has(p.category)) positions.set(p.category, 99999)
  const paths = [...positions].filter(([id])=>children.has(id))
    .map(([id,rank])=>({...children.get(id),rank}))
  const {links: _links, ...fields} = p
  return {...fields, ...primary, paths,
    ...productDisplay(p),
    keywords:normalize([p.brand,p.name,...paths.flatMap(c=>[categories[c.group].name,c.sub])].join(' '))}
}

export function installCategories(rows) {
  const groups = rows.filter(c => c.parent == null).map(c => ({...c}))
  children.clear()
  groups.forEach((g, group) => {
    g.subs = rows.filter(c => c.parent === g.id).map(c => {
      children.set(c.id, {group, sub:c.name})
      return c.name
    })
  })
  categories.splice(0,categories.length,...groups)
}

export function installCatalog(data) {
  installCategories(data.categories)
  const links = new Map()
  for (const {id,category,position} of data.links) {
    if (!links.has(id)) links.set(id, new Map())
    links.get(id).set(category, position)
  }
  const items = data.products.map(p => {
    const item = buildProduct(p, links.get(p.id) || [])
    if (!item) throw Error('상품 분류를 확인해 주세요.')
    return item
  })
  if (!items.length) throw Error('등록된 상품이 없습니다.')
  products.splice(0,products.length,...items)
  for (const id in byId) delete byId[id]
  for (const p of items) byId[p.id]=p
  catalogComplete.value = true
}

// 검색 API가 보낸 최신 상품 정보(links 포함)를 화면용 상품 객체로 바꿔 돌려준다.
// 이미 아는 상품은 같은 객체를 최신 값으로 갱신하고, 첫 화면 이후 추가된 상품은 목록에 더한다.
// 그래서 장바구니·찜·상품 상세처럼 byId를 쓰는 화면도 검색 후에는 최신 정보를 쓴다.
export function rememberProducts(rows = []) {
  return rows.map(row => {
    // 배포 전환 중 이전 백엔드가 상품 ID만 보내도 받아둔 상품으로 표시한다.
    if (typeof row === 'number') return byId[row]
    const item = buildProduct(row, (row.links || []).map(l => [l.category, l.position]))
    if (!item) return null
    if (byId[item.id]) return Object.assign(byId[item.id], item)
    products.push(item)
    return byId[item.id] = item
  }).filter(Boolean)
}
