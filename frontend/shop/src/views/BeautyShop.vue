<script setup>
import BuyChoice from '../components/BuyChoice.vue'
import CategoryTrail from '../components/CategoryTrail.vue'
import ShopCategoryMenu from '../components/ShopCategoryMenu.vue'
import ShopFooter from '../components/ShopFooter.vue'
import ProductPagination from '../components/ProductPagination.vue'
import RelatedProducts from '../components/RelatedProducts.vue'
import ProductReviews from '../components/ProductReviews.vue'
import ProductQuestions from '../components/ProductQuestions.vue'
import ProductGuide from '../components/ProductGuide.vue'
import ProductDisclosure from '../components/ProductDisclosure.vue'
import { fetchProductStats } from '../services/product_board'
import { ref, computed, watch, nextTick, onMounted, onUnmounted } from 'vue'
import {useRoute,useRouter} from 'vue-router'
const route=useRoute(),router=useRouter()
import MyPage from './MyPage.vue'
import {accountPages,orderLabel,reviewableOrder,reviewBlockedReason} from '../services/account'
import {useMember} from '../services/member'
import SignupForm from './SignupForm.vue'
import Icon from '../components/ShopIcon.vue'
import StoreLocationMap from '../components/StoreLocationMap.vue'
import { useSearch } from '../services/search'
import { useCatalogPage } from '../services/catalog_page'
import { shopName } from '../services/shop_name'
import { behaviorTracker } from '../services/behavior'
import { findBanner, selectBannerProducts } from '../services/banner_catalog'
import { cleanAddress, sameAddress, fetchRecentAddresses, deliveryRegion } from '../services/delivery'
import { catalogComplete, products, byId, stores, storeList as branches, storeRegions, storesReady, loadStores, closestStores, campaigns, pausedMenus, categories, rememberProducts, buyLimit, ratingScore, reviewCount, shippingFee, benefitBadges, fetchStock, createStockTracker, productDisplay } from '../services/catalog'
import { storeDisplayName, storeLocation, useStockRequest, locationErrorMessage, reverseGeocodeCoordinates } from '../services/store_stock'
import '../styles/shop.css'
import '../styles/play.css'
import '../styles/experience.css'

const money = (n) => n.toLocaleString('ko-KR') + '원'
const behavior = behaviorTracker()
const trackBehavior = (type, details) => behavior?.track(type, details)
const activeBanner = computed(() => findBanner(route.query.banner))
const entrySource = () => activeBanner.value ? 'banner' : term.value ? 'search' : group.value >= 0 ? 'category' : 'home'
const flushBehavior = () => { void behavior?.flush() }
onMounted(() => window.addEventListener('pagehide', flushBehavior))
onUnmounted(() => { window.removeEventListener('pagehide', flushBehavior); flushBehavior() })
// 현재 페이지 밖의 상품도 저장된 장바구니·찜·최근 본 상품에 있을 수 있다.
const validId = id => Number.isSafeInteger(id) && id > 0 && (!catalogComplete.value || Boolean(byId[id]))
const validItems = items => items && typeof items === 'object' && !Array.isArray(items) &&
  Object.entries(items).every(([id,n]) => validId(Number(id)) && String(Number(id)) === id && Number.isInteger(n) && n > 0 && n <= 20)
function saved(key, fallback) {
  const state = ref(fallback)
  try {
    const value = JSON.parse(localStorage.getItem('omni:products:' + key))
    // 매장 목록을 받기 전이라 형식만 보고, 없는 매장은 목록을 받은 뒤 바로잡는다.
    if (key === 'store' && typeof value === 'string' && /^ST-[A-Za-z0-9]{1,29}$/.test(value)) state.value = value
    if (key === 'storeConfirmed' && typeof value === 'boolean') state.value = value
    if (key === 'cart' && validItems(value)) state.value = value
    if (Array.isArray(value)) {
      if (key === 'likes' || key === 'recent') state.value = value.filter(validId)
    }
  } catch {}
  watch(
    state,
    (v) => {
      try {
        localStorage.setItem('omni:products:' + key, JSON.stringify(v))
      } catch {}
    },
    { deep: true },
  )
  return state
}
for(const key of ['cart','likes','orders','recent','store']){
  try { localStorage.removeItem('omni:'+key) } catch {}
}
const guestCart = saved('cart', {})
const guestLikes = saved('likes', [])
watch(catalogComplete, ready => {
  if (!ready) return
  for (const id of Object.keys(guestCart.value)) {
    if (!byId[id]) delete guestCart.value[id]
  }
  guestLikes.value = guestLikes.value.filter(validId)
})
const {user,account,busy,error,cart,likes,orders,action,refresh,waitForSave,sessionReady}=useMember(
  guestCart,guestLikes,go,toast)
function go(page){
  if(page==='home') browse()
  else show(page)
}
async function saveReview(review) {
  await action('review', review)
  if (error.value) return false
  const saved = account.value.reviews.find(item => item.order === review.order && item.id === review.id)
  if (saved?.body !== review.body || saved.stars !== review.stars) return false
  toast(review.edit ? '리뷰를 수정했어요.' : '리뷰를 등록했어요.')
  return true
}
const store = saved('store', '')
const storeConfirmed = saved('storeConfirmed', false)
const preferredStore = computed(() => {
  const id = account.value.preferred_store_id || (storeConfirmed.value ? store.value : '')
  return branches.find(branch => branch.i === id) || null
})
const storeMenuOpen = ref(false)
const mapFocusRequest = ref(0)
const mapFocusTarget = ref('store')
function openPreferredStore() {
  const id = preferredStore.value?.i
  if (!id) return
  show('매장 재고 찾기', current.value, id, '#store-location-map')
  storeMenuOpen.value = false
}
function openStorePage() {
  storeMenuOpen.value = false
  if (preferredStore.value?.i) openPreferredStore()
  else openStoreLocationMap()
}
function openStoreLocationMap() {
  storeMenuOpen.value = false
  const id = preferredStore.value?.i || ''
  show('매장 재고 찾기', current.value, id, '#store-location-map')
}
async function confirmStore(id) {
  const selected = branches.find(branch => branch.i === id)
  if (!selected || busy.value) return
  const owner = user.value?.user_id
  if (owner) {
    const { name, age, gender } = account.value
    await action('profile', { name, age, gender, preferred_store_id: id })
    if (error.value || owner !== user.value?.user_id) return
  } else {
    try { localStorage.setItem('omni:products:store', JSON.stringify(id)) }
    catch { return toast('매장을 저장하지 못했어요. 브라우저 저장 설정을 확인해 주세요.') }
  }
  store.value = id
  storeConfirmed.value = true
  behavior?.setRegion(selected.region_id, 'confirmed_store')
  toast('관심 매장을 확인했어요.')
}
function findNearbyStores() {
  byStore.value = true
  show('매장 재고 찾기', current.value, '', '#nearby-stores')
  useCurrentLocation()
}
async function showNearbyStore(b) {
  region.value = b.region || region.value
  city.value = b.city || ''
  branch.value = ''
  inventoryCode.value = b.code
  byStore.value = true
  mapFocusTarget.value = 'store'
  mapFocusRequest.value++
  await nextTick()
  document.getElementById('store-location-map')?.scrollIntoView({behavior:'smooth', block:'center'})
}
const region = ref('서울')
const city = ref('')
const inventoryCode = ref('')
const stockLookup = ref('')
const userLocation = ref(null)
const userLocationAddress = ref('')
const resolvingLocationAddress = ref(false)
const locating = ref(false)
const locationError = ref('')
const nearbyHeading = ref()
watch(()=>account.value.preferred_store_id,id=>{if(stores[id])store.value=id})
// 관심 매장이 없거나 DB에 없으면 임의 매장을 선택된 관심 매장으로 표시하지 않는다.
watch(storesReady, ready => {
  if (!ready) return
  const preferred = account.value.preferred_store_id
  if (stores[preferred]) {
    store.value = preferred
  } else if (!storeConfirmed.value || !stores[store.value]) {
    store.value = ''
    storeConfirmed.value = false
  }
}, {immediate:true})
if (!storesReady.value) loadStores().catch(() => toast('매장 목록을 불러오지 못했어요. 잠시 후 다시 시도해 주세요.'))
const topVisible=ref(false)
const purchaseScrolling = ref(false)
let purchaseScrollTimer

function trackScroll() {
  topVisible.value = window.scrollY > 480
  if (panel.value !== '상품 상세') return

  purchaseScrolling.value = true
  clearTimeout(purchaseScrollTimer)
  purchaseScrollTimer = setTimeout(() => {
    purchaseScrolling.value = false
  }, 120)
}
function toTop(){window.scrollTo({top:0,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'})}
onMounted(()=>{trackScroll();window.addEventListener('scroll',trackScroll,{passive:true})})
onUnmounted(() => {
  window.removeEventListener('scroll', trackScroll)
  clearTimeout(purchaseScrollTimer)
})
const stats=ref({})
// 첫 화면 목록 이후 바뀐 온라인 재고(상품 ID → 수량). 상세 열기·장바구니·주문·취소 때 갱신하고 목록 값보다 우선한다.
// 좋아요 등으로 stats를 덮어써도 지워지지 않도록 따로 둔다. 상품별 최근 요청의 응답만 반영한다.
const stocks=ref({})
const stockTracker=createStockTracker()
async function refreshStock(ids){
  const ticket=stockTracker.begin(ids)
  stockTracker.apply(stocks.value,ticket,await fetchStock(ids))
}
// 찜 수 변경과 별도로 관리하고, 상품 전환 시 이전 응답을 무시한다.
const disclosure = ref(null)
const detailStock = ref(null)
const disclosureState = ref('loading')
const detailImages = ref([])
const productReviews = ref(null)
let detailRequest = 0
async function detailStats(id){
  const request = ++detailRequest
  disclosure.value = null
  detailStock.value = null
  detailImages.value = []
  disclosureState.value = 'loading'
  const ticket=stockTracker.begin([id])
  try{
    const data = await fetchProductStats(id)
    if (request !== detailRequest || panel.value !== '상품 상세' || current.value.id !== id) return
    if (!data) throw Error('상품 정보를 찾을 수 없습니다.')
    const { disclosure: info, product, store_stock, review_board, question_board, examples, detail_image_urls, ...summary } = data
    detailImages.value = detail_image_urls ?? []
    detailStock.value = store_stock ?? null
    if (product?.id === id) {
      current.value = { ...current.value, ...product, ...productDisplay(product), question_board, examples }
    }
    stats.value[id] = { likes: current.value.likes, ...summary }
    if(Number.isInteger(data?.stock))stockTracker.apply(stocks.value,ticket,{[id]:data.stock})
    disclosure.value = info
    disclosureState.value = 'ready'
    await nextTick()
    if (request === detailRequest && panel.value === '상품 상세' && current.value.id === id &&
        document.visibilityState !== 'hidden') trackBehavior('PRODUCT_VIEWED', { product_id: id,
          entry_source: ['banner', 'search', 'category', 'home'].includes(route.query.entry) ? route.query.entry : 'direct' })
  }catch {
    if (request === detailRequest) disclosureState.value = 'error'
  }
}
// 상품 상세를 열 때 받은 최신 재고가 있으면 그 값으로 구매 가능 수량을 정한다.
const stockLimit=p=>buyLimit(Number.isInteger(stocks.value[p.id])?{stock:stocks.value[p.id]}:p)
function stockToast(p){
  toast(stockLimit(p)?'재고가 '+stockLimit(p)+'개 남아 더 주문할 수 없어요.':'품절된 상품이에요.')
}
const pendingBuy=ref(null)
function buy(p,n=1){
  if(n>stockLimit(p))return stockToast(p)
  pendingBuy.value={id:p.id,quantity:n}
  if(!user.value)return go('로그인')
  openBuy()
}
function openBuy(){
  const {id,quantity}=pendingBuy.value
  pendingBuy.value=null
  router.push({path:'/',query:{page:'주문서',id,buy:id,quantity}})
}
async function login(email,password){
  await action('login',{email,password})
  if(!user.value||error.value)return
  if(pendingBuy.value)openBuy()
  else go('마이페이지')
}
const direct=computed(()=>{
  const id=Number(route.query.buy), quantity=Number(route.query.quantity)
  if(panel.value==='주문서' && byId[id] && Number.isInteger(quantity)&&quantity>0&&quantity<=20)
    return {id,quantity}
  return null
})
const quantities=computed(()=>direct.value?{[direct.value.id]:direct.value.quantity}:cart.value)
const tool=ref('')
const tools=['퍼프','브러시','스펀지','툴 클렌징']
const selectedBrands=ref([])
const expandedBrands=ref(false)
const chosenSub=computed(()=>sub.value==='메이크업 툴')
function hasTool(p){
  if(!chosenSub.value||!tool.value)return true
  const patterns={'퍼프':/퍼프/,'브러시':/브러시|브러쉬/,'스펀지':/스펀지|스폰지/,'툴 클렌징':/클리너|클렌|세척|워시|클린|세정/}
  return patterns[tool.value].test(p.name)
}
const slide = ref(0),
  hero = computed(() => campaigns[slide.value])
const showHomeBanner = computed(() => !panel.value && view.value === 'home')
const desktopCategories = ref(false)
const homeCategoryRail = computed(() => showHomeBanner.value && desktopCategories.value)
const menuOpen = ref(null)
const categoryMenuVisible = computed(() => menuOpen.value ?? homeCategoryRail.value)
const categoryToggle = ref(null)
const categoryDock = ref(null)
let categoryLayout
function syncCategoryLayout(event) {
  desktopCategories.value = event.matches
  menuOpen.value = null
}
onMounted(() => {
  categoryLayout = window.matchMedia('(min-width: 1024px)')
  syncCategoryLayout(categoryLayout)
  categoryLayout.addEventListener('change', syncCategoryLayout)
})
onUnmounted(() => categoryLayout?.removeEventListener('change', syncCategoryLayout))

function closeCategoryMenu() {
  if (!categoryMenuVisible.value) return
  menuOpen.value = false
  categoryToggle.value?.focus()
}
async function focusFirstCategory() {
  menuOpen.value = true
  await nextTick()
  categoryDock.value?.querySelector('.categoryName')?.focus()
}
function browseCategory(name, index, child) {
  menuOpen.value = false
  browse(name, index, child)
}
const recentKey=computed(()=>user.value?'omni:recent:member:'+user.value.user_id:'omni:products:recent')
const recent=ref([])
function readRecent(){
  try{
    const ids=JSON.parse(localStorage.getItem(recentKey.value))
    return Array.isArray(ids)?ids.filter(validId).slice(0,12):[]
  }catch{return []}
}
const brands = computed(() => [...new Set(products.map(p=>p.brand))])
function brandShop(name){
  behavior?.setBanner(null)
  router.push({path:'/',query:{list:name,brand:name}})
}
const lookup = ref(''),
  byStore = ref(false)
const mood = ref('전체')
const themes = {전체:'', 립:'립', 색조:'메이크업', 패치:'패치', 스킨케어:'스킨케어', 헤어:'헤어케어', 향수:'향수'}
const picks = computed(() => products.filter(p=>match(p,themes[mood.value])).sort(comparePopularity).slice(0,10))
function checkStock(value = '') {
  show('매장 재고 찾기',current.value,value)
}
const ageGroups = {'10대':'패치|틴트','20대':'립|색조|메이크업','30대':'세럼|에센스','40대':'보습|탄력','50대 이상':'크림|탄력'}
const age=ref(''), area=ref('')
// 목록 메뉴 중 열려 있는 것만 보여 준다. (닫힌 메뉴는 catalog.js의 pausedMenus)
const listMenus=['전체 상품','랭킹','신상품','세일'].filter(name=>!pausedMenus.has(name))
function lucky(){
  if(pausedMenus.has('뷰티 추천')) return
  const pool=products.filter(p=>(!age.value || new RegExp(ageGroups[age.value]).test(p.keywords)) &&
    (area.value==='' || (areaStock.data.value?.[p.id] ?? 0)>0))
  const others=pool.filter(p=>p.id!==current.value.id)
  const items=others.length?others:pool
  if(!items.length) return toast('이 조건에 맞는 상품이 없어요.')
  const pick=items[Math.floor(Math.random()*items.length)]
  router.push({query:{page:'뷰티 추천',id:pick.id,age:age.value,area:area.value}})
}
const query = ref(''),
  term = ref(''),
  group = ref(-1),
  sub = ref(''),
  view = ref('home'),
  sort = ref('인기순')
const paused=ref(false)
const backwards=ref(false)
function moveSlide(step){
  backwards.value=step<0
  slide.value=(slide.value+step+campaigns.length)%campaigns.length
}
const panel = ref(''),

  current = ref(products[0]),
  qty = ref(1)
watch([slide,paused,view,panel],(_,__,cleanup)=>{
  if(paused.value || view.value!=='home' || panel.value) return
  const timeout=setTimeout(()=>moveSlide(1),5000)
  cleanup(()=>clearTimeout(timeout))
},{immediate:true})
const stockSearch = ref(''),
  branch = ref(''),
  recipient = ref(''),
  postcode = ref(''),
  detail = ref(''),
  detailField = ref(),
  finder = ref(),
  searching = ref(false),
  manual = ref(location.protocol==='file:'),
  loading = ref(false),
  address = ref(''),
  notice = ref('')
const key = (s) => s.toLowerCase().replaceAll(' ', '')
const match = (p, s) => p.keywords.includes(key(s))
const rank = p => Math.min(...p.paths.map(c=>c.rank))
function comparePopularity(a, b) {
  return (b.source_review_count ?? 0) - (a.source_review_count ?? 0) || a.id - b.id
}
const limit=ref(40)
watch(() => route.fullPath, () => { limit.value = 40 })
const productPageSize = 20
const listPage = ref(1)
const listHeading = ref(null)
const routeReady = ref(false)
watch([() => route.fullPath, sort, selectedBrands, tool], () => { listPage.value = 1 })
const searchSort = {'인기순':'source_reviews','낮은 가격순':'low','높은 가격순':'high','할인율순':'sale','신상품순':'new'}
const searchFocused = ref(false)
const {results: searchSuggestions, pending: suggestionsPending, failed: suggestionsFailed} =
  useSearch('search/storefront/products', () => searchFocused.value && query.value.trim().length >= 2 &&
    query.value.trim() !== term.value.trim() ? {q: query.value.trim(), sort: 'source_reviews', page_size: 5} : null,
  250, items => items.map(item => ({id: item.id, brand: item.brand, name: item.name})))
const {results: productResults, total: productTotal, pending: searchPending, failed: searchFailed,
  currentPage: searchPage, goToPage: goToSearchPage, retry: retrySearch} =
  useSearch('search/storefront/products', () => term.value.trim() ? {
    q: term.value.trim(), sort: searchSort[sort.value] || 'rank',
    ...(group.value >= 0 ? { category_id: categories[group.value].id } : {}),
    ...(route.query.brand ? { brand: route.query.brand } : {}),
  } : null, 0, rememberProducts, ({params, page, total, action}) => {
    trackBehavior('SEARCH_PERFORMED', { search_request_id: crypto.randomUUID(),
      entry_source: 'search', query_length: Math.min(150, params.q.length), result_count: total, page,
      search_action: action, ...(params.category_id ? { category_id: params.category_id } : {}) })
  }, {pageSize: productPageSize})
const pageRequest = computed(() => {
  if (!routeReady.value || catalogComplete.value || panel.value || term.value.trim() || activeBanner.value) return null
  const home = view.value === 'home'
  return {
    page: home ? 1 : listPage.value, pageSize: home ? 10 : productPageSize,
    sort: searchSort[sort.value] || 'source_reviews', theme: home ? themes[mood.value] : '',
    group: categories[group.value]?.id, sub: sub.value, tool: tool.value,
    selected: route.query.brand ? [route.query.brand] : [...selectedBrands.value],
  }
})
const cards = useCatalogPage(pageRequest, ids => {
  for (const id of ids) delete stocks.value[id]
  return refreshStock(ids)
})
const productPending = computed(() => pageRequest.value ? cards.pending.value : searchPending.value)
const productFailed = computed(() => pageRequest.value ? cards.failed.value : searchFailed.value)
function retryProducts() {
  if (pageRequest.value) cards.retry()
  else retrySearch()
}
const bannerProducts = computed(() => selectBannerProducts(products, activeBanner.value?.id, stocks.value))
const filtered = computed(() => (activeBanner.value && !panel.value ? bannerProducts.value : term.value.trim() ? productResults.value : products).filter(
    (p) =>
      hasTool(p) && (view.value!=='세일'||p.price<p.list) &&
      (group.value < 0 || p.paths.some(c=>c.group===group.value && (!sub.value || c.sub===sub.value))) &&
      (!route.query.brand || p.brand === route.query.brand) &&
      (view.value !== '찜한 상품' || likes.value.includes(p.id)),
  ))
const availableBrands=computed(()=>pageRequest.value ? cards.brands.value :
  [...new Set(filtered.value.map(p=>p.brand))].sort((a,b)=>a.localeCompare(b,'ko')))
const listing=computed(()=>{
  const list=filtered.value.filter(p=>!selectedBrands.value.length||selectedBrands.value.includes(p.brand))
  if (term.value.trim()) return list
  if (sort.value === '인기순') list.sort(comparePopularity)
  if (view.value === '신상품' && sort.value === '신상품순') list.reverse()
  if (sort.value === '낮은 가격순') list.sort((a, b) => a.price - b.price)
  if (sort.value === '높은 가격순') list.sort((a, b) => b.price - a.price)
  if (sort.value === '할인율순') list.sort((a, b) => b.sale - a.sale)
  return list
})
const listCount = computed(() => pageRequest.value ? cards.total.value : term.value.trim() ? productTotal.value : listing.value.length)
const pageCount = computed(() => Math.ceil(listCount.value / productPageSize))
const currentListPage = computed(() => term.value.trim() ? searchPage.value : listPage.value)
const displayedProducts = computed(() => {
  if (pageRequest.value) return cards.items.value
  if (view.value === 'home') return picks.value
  if (term.value.trim()) return listing.value
  const start = (listPage.value - 1) * productPageSize
  return listing.value.slice(start, start + productPageSize)
})
watch([pageCount, productPending], ([count, pending]) => {
  if (pending || productFailed.value) return
  if (term.value.trim()) {
    if (count && searchPage.value > count) goToSearchPage(count)
  } else {
    listPage.value = Math.min(listPage.value, count || 1)
  }
})
function selectListPage(page) {
  if (page === currentListPage.value || productPending.value) return
  if (term.value.trim()) goToSearchPage(page)
  else listPage.value = page
  listHeading.value?.focus({ preventScroll: true })
  listHeading.value?.scrollIntoView({ block: 'start' })
}
const basket = computed(() => products.filter((p) => quantities.value[p.id]))
const count = computed(() => Object.values(cart.value).reduce((a, b) => a + b, 0))
const total = computed(() => basket.value.reduce((n, p) => n + p.price * quantities.value[p.id], 0))
const shipping = computed(() => shippingFee(total.value))
// 담은 수량이 남은 재고보다 많으면 주문 전에 막는다. 최종 확인과 차감은 서버가 한다.
const stockShort = computed(() => basket.value.some(p => quantities.value[p.id] > stockLimit(p)))
const payMethods = ['카드', '계좌이체', '간편결제']
const payMethod = ref('카드')
// 상품 상세의 선택 매장 재고와 뷰티 추천의 지역 매장 재고는 DB 매장 재고(상품 ID → 수량)를 쓴다.
const myStoreStock = useStockRequest(() => preferredStore.value && panel.value === '상품 상세' && disclosureState.value === 'ready' && !detailStock.value
  ? 'stores/' + encodeURIComponent(preferredStore.value.i) : '')
const areaStock = useStockRequest(() => panel.value === '뷰티 추천' && area.value
  ? 'stores/' + encodeURIComponent(area.value) : '')
// 매장 재고를 받기 전이면 null, 받은 뒤 목록에 없는 상품은 그 매장 재고 0이다.
const myStoreQuantity = computed(() => detailStock.value ? detailStock.value[preferredStore.value?.i] ?? 0
  : myStoreStock.data.value ? myStoreStock.data.value[current.value.id] ?? 0 : null)
const myStoreLabel = computed(() => disclosureState.value === 'error' || myStoreStock.failed.value ? '재고 확인 실패'
  : myStoreQuantity.value === null ? '재고 확인 중'
  : myStoreQuantity.value ? myStoreQuantity.value.toLocaleString('ko-KR') + '개 남음' : '품절')
const isStockPage = computed(() => panel.value === '매장 재고 찾기')
const inventory = useStockRequest(() => isStockPage.value ? 'stores' : '')
const inventoryBranches = computed(() => (inventory.data.value ?? []).map(b => ({
  ...b, ...storeLocation(b), displayName: storeDisplayName(b),
})))
const inventoryRegions = computed(() => storeRegions.filter(name => inventoryBranches.value.some(b => b.region === name)))
const gyeonggiCities = computed(() => [...new Set(inventoryBranches.value.filter(b => b.city).map(b => b.city))]
  .sort((a, b) => a.localeCompare(b, 'ko')))
const inventoryStore = computed(() => storeList.value.find(b => b.code === inventoryCode.value))
const coordinates = computed(() => inventoryStore.value ? [inventoryStore.value.lat, inventoryStore.value.lon].join(',') : '')
const storeStock = useStockRequest(() => isStockPage.value && inventoryStore.value
  ? 'stores/' + encodeURIComponent(inventoryStore.value.code) : '')
const productStock = useStockRequest(() => isStockPage.value && !byStore.value
  ? 'products/' + current.value.id : '')
const nearbyStores = computed(() => userLocation.value && (byStore.value || productStock.data.value)
  ? closestStores(userLocation.value, inventoryBranches.value,
    b => byStore.value ? null : productStock.data.value[b.code] ?? 0)
  : [])
function stockLabel(data, id, suffix = '개 남음') {
  if (!data) return '—'
  const count = data[id] ?? 0
  return count ? count.toLocaleString('ko-KR') + suffix : '품절'
}
const formatDistance = new Intl.NumberFormat('ko-KR', {maximumFractionDigits: 1})
function useCurrentLocation() {
  if (!navigator.geolocation) {
    locationError.value = '이 브라우저에서는 현재 위치를 확인할 수 없어요.'
    return
  }
  locating.value = true
  locationError.value = ''
  navigator.geolocation.getCurrentPosition(({coords}) => {
    const location = {lat: coords.latitude, lon: coords.longitude, accuracy: coords.accuracy}
    userLocation.value = location
    mapFocusTarget.value = 'user'
    mapFocusRequest.value++
    userLocationAddress.value = ''
    resolvingLocationAddress.value = true
    reverseGeocodeCoordinates(location).then(address => { userLocationAddress.value = address })
      .catch(() => { userLocationAddress.value = '' })
      .finally(() => { resolvingLocationAddress.value = false })
    locating.value = false
  }, (error) => {
    userLocation.value = null
    locationError.value = locationErrorMessage(error)
    locating.value = false
  }, {timeout: 15000, maximumAge: 60000, enableHighAccuracy: false})
}
const rankBox=ref()
const stockGroup=ref(-1)
const stockStoreSort = ref('code')
const categoryItems = computed(() => products.filter(p => stockGroup.value < 0 || p.paths.some(c=>c.group === stockGroup.value)))
const rankedItems = computed(() => [...categoryItems.value]
  .sort((a,b)=>rank(a)-rank(b)).slice(0,6))
function selectRank(p){
  rankBox.value.open=false
  stockSearch.value=''
  branch.value=''
  current.value=p
  byStore.value=false
  document.getElementById('stockControls')?.scrollIntoView({behavior:'smooth'})
}
const {results: stockProductResults, total: stockProductTotal, pending: stockProductPending, failed: stockProductFailed,
  hasMore: moreStockProducts, loadMore: loadMoreStockProducts, retry: retryStockProducts} =
  useSearch('search/products', () => stockSearch.value.trim() ? {
    q: stockSearch.value.trim(), sort: 'id',
    ...(stockGroup.value >= 0 ? { category_id: categories[stockGroup.value].id } : {}),
  } : null, 200, rememberProducts)
const stockItems = computed(() => {
  if (!stockSearch.value.trim()) return categoryItems.value
  return stockProductResults.value
})
const stockRows = ref()
watch([inventoryCode, stockItems], () => {
  if(panel.value==='매장 재고 찾기') limit.value=40
  if (stockRows.value) stockRows.value.scrollTop = 0
})
watch(stockItems, (items) => {
  if (panel.value !== '매장 재고 찾기') return
  if (items.length && !items.some((p) => p.id === current.value.id)) current.value = items[0]
})
const matchBranch=(b,q)=>key(b.name).includes(key(q)) || key(b.code).includes(key(q))
const storeList = computed(() => inventoryBranches.value.filter(b =>
  b.region === region.value && (!city.value || b.city === city.value) && matchBranch(b, branch.value.trim()),
))
const stockStores = computed(() => {
  const matches = [...storeList.value]
  if (stockStoreSort.value === 'quantity' && productStock.data.value) {
    const stock = productStock.data.value
    matches.sort((a, b) => (stock[b.code] ?? 0) - (stock[a.code] ?? 0))
  }
  return matches
})
watch([stockStoreSort, current], () => {
  if (panel.value === '매장 재고 찾기' && !byStore.value) limit.value = 40
})
const selectedBranch = computed({
  get: () => inventoryStore.value?.code ?? '',
  set: code => inventoryCode.value = code,
})
watch(branch, () => {
  if (storeList.value.length === 1) inventoryCode.value = storeList.value[0].code
  limit.value = 40
})
function selectRegion() {
  city.value = ''
  selectCity()
}
function selectCity() {
  branch.value = ''
  limit.value = 40
  if (selectedBranch.value === '' && storeList.value.length) inventoryCode.value = storeList.value[0].code
}
watch([inventoryBranches, stockLookup], ([items, input]) => {
  if (!items.length) return
  const found = input && items.find(b => matchBranch(b, input))
  const selected = found || items.find(b => b.code === inventoryCode.value) ||
    items.find(b => b.region === region.value) || items[0]
  inventoryCode.value = selected.code
  region.value = selected.region
  if (found) {
    city.value = selected.city
    byStore.value = true
    stockSearch.value = ''
  }
})
function browse(name = 'home', i = -1, child = '', q = '') {
  behavior?.setBanner(null)
  router.push({path:'/',query:name==='home'?{}:{list:name,group:i>=0?i:undefined,sub:child||undefined,q:q||undefined}})
}
function openBanner(id) {
  if (!findBanner(id)) return
  behavior?.setBanner(id)
  trackBehavior('BANNER_CLICKED', { entry_source: 'banner' })
  router.push({ path: '/', query: { banner: id } })
}
// 상품 상세에서 질문하기: 상품 Q&A 작성 화면을 이 상품이 선택된 상태로 연다.
function askAbout(p){
  router.push({path:'/',query:{page:'상품 Q&A 내역',id:p.id,ask:'1'}})
}
// 상품 상세에서 리뷰 쓰기: 리뷰를 쓸 수 있는 주문의 상세로 옮겨 작성 칸을 연다.
// 화면을 연 뒤 배송이 끝났을 수 있으므로, 없으면 주문을 새로 받아 한 번 더 확인한다.
async function writeReview(p){
  reviewNotice.value=''
  clearTimeout(reviewNoticeTimer)
  const find=()=>reviewableOrder(orders.value,account.value.reviews,p.id)
  if(user.value && !find()){
    await refresh()
    if(error.value || panel.value!=='상품 상세' || current.value.id!==p.id)return
  }
  if(!user.value)return go('로그인')
  const order=find()
  if(order)return router.push({path:'/',query:{page:'주문 상세',order,review:p.id}})
  const reason=reviewBlockedReason(orders.value,account.value.reviews,p.id)
  if(reason==='구매 이력이 없습니다.'){
    reviewNotice.value=reason
    clearTimeout(reviewNoticeTimer)
    reviewNoticeTimer=setTimeout(()=>{reviewNotice.value=''},3000)
  }else toast(reason)
}
const reviewNotice=ref('')
let reviewNoticeTimer
onUnmounted(()=>clearTimeout(reviewNoticeTimer))
function show(page,p=current.value,value='',hash=''){
  router.push({path:'/',query:{page,id:p?.id,lookup:value||undefined,
    ...(page === '상품 상세' ? { entry: panel.value === '상품 상세' ? route.query.entry : entrySource(),
      banner: behavior?.banner() || undefined } : {}),
    mode:page==="매장 재고 찾기" && panel.value==="상품 상세"?"product":undefined},hash})
}
const categoryVisit = ref(null)
watch(()=>route.fullPath,async()=>{
  reviewNotice.value=''
  clearTimeout(reviewNoticeTimer)
  const params = Object.fromEntries(Object.entries(route.query).filter(([, value]) => typeof value === 'string'))
  if (params.q || params.group) behavior?.setBanner(null)
  if (findBanner(params.banner)) behavior?.setBanner(params.banner)
  if (params.page === '재입고 알림') {
    router.replace({path:'/',query:{page:'마이페이지'}})
    return
  }
  // 닫힌 메뉴 주소(즐겨찾기·공유 링크)는 목록이면 전체 상품, 추천이면 홈으로 돌린다.
  if(pausedMenus.has(params.list) || pausedMenus.has(params.page)){
    router.replace({path:'/',query:pausedMenus.has(params.list)?{list:'전체 상품'}:{}})
    return
  }
  menuOpen.value = null
  tool.value=''
  selectedBrands.value=[]
  expandedBrands.value=false
  if(!['로그인','회원가입'].includes(params.page))pendingBuy.value=null
  const name=activeBanner.value?.name||params.list||'home',i=Number(params.group??-1),child=params.sub||'',q=params.q||''
  searching.value=false
  age.value=Object.hasOwn(ageGroups,params.age)?params.age:''
  area.value=typeof params.area==='string' && /^ST-[A-Za-z0-9]{1,29}$/.test(params.area)?params.area:''
  panel.value=params.page==='주문 내역'?'주문/배송 조회':params.page||''
  error.value=''
  if(panel.value==='개인정보 이용·제공 내역' || panel.value==='주문 상세') refresh()
  notice.value=''
  current.value=byId[Number(params.id)]||products[0]
  view.value = name
  group.value = categories[i]?i:-1
  sub.value = child
  query.value = term.value = q
  sort.value = activeBanner.value ? '추천순' : name === '세일' ? '할인율순' : name === '신상품' ? '신상품순' : '인기순'
  routeReady.value = true
  if (activeBanner.value && !panel.value) refreshStock(selectBannerProducts(products, activeBanner.value.id, {}, 120).map(p => p.id))
  if(panel.value==='상품 상세'){
    detailStats(current.value.id)
    qty.value=1
  }
  if(panel.value==='매장 재고 찾기'){
    stockGroup.value=-1
    stockStoreSort.value='code'
    byStore.value=params.mode!=='product'
    branch.value=stockSearch.value=''
    stockLookup.value = stockSearch.value = (params.lookup || '').trim()
  }
  if (route.hash !== '#nearby-stores') window.scrollTo(0,0)
  const path = route.fullPath
  await nextTick()
  if (route.fullPath === path && !panel.value && group.value >= 0) categoryVisit.value = path
},{immediate:true,flush:'sync'})
watch([categoryVisit, productPending, productFailed], ([path, pending, failed]) => {
  if (!path || path !== route.fullPath || pending || failed || group.value < 0) return
  categoryVisit.value = null
  trackBehavior('CATEGORY_VIEWED', {entry_source: 'category', category_id: categories[group.value].id,
    result_count: listCount.value})
})
watch([nearbyHeading, () => route.hash], ([heading, hash]) => {
  if (heading && hash === '#nearby-stores') {
    heading.focus({preventScroll:true})
    heading.scrollIntoView({block:'start'})
  }
}, {flush:'post'})
watch([inventoryStore, () => route.hash], async ([selected, hash]) => {
  if (!selected || hash !== '#store-location-map') return
  await nextTick()
  document.getElementById('store-location-map')?.scrollIntoView({block:'center'})
  mapFocusTarget.value = 'store'
  mapFocusRequest.value++
}, {flush:'post'})
function search(q) {
  q = q.trim()
  searchFocused.value = false
  browse(q ? '“' + q + '” 검색 결과' : '전체 상품', -1, '', q)
}
function like(id) {
  const info=stats.value[id] || byId[id] || {}
  const liked = likes.value.includes(id)
  stats.value[id]={reviews:info.reviews,reviews_capped:info.reviews_capped,likes:Math.max(0,(info.likes ?? 0)+(liked?-1:1))}
  likes.value = liked ? likes.value.filter((x) => x !== id) : [...likes.value, id]
  if (!liked) showProductFeedback({id, text:'좋아요', liked:true})
  else if (productFeedback.value?.id === id && productFeedback.value.liked) productFeedback.value = null
}
let timer
function toast(s) {
  notice.value = s
  clearTimeout(timer)
  timer = setTimeout(() => (notice.value = ''), 2200)
}
onUnmounted(() => clearTimeout(timer))
const productFeedback = ref(null)
let feedbackTimer
function showProductFeedback(feedback) {
  productFeedback.value = feedback
  clearTimeout(feedbackTimer)
  feedbackTimer = setTimeout(() => productFeedback.value = null, 1000)
}
let adding=false
onUnmounted(() => clearTimeout(feedbackTimer))
async function add(p,n=1,openCart=false){
  if(adding)return
  const previous=cart.value[p.id]||0
  if(previous+n>stockLimit(p))return stockLimit(p)<20?stockToast(p):toast('상품별 최대 20개까지 담을 수 있어요.')
  adding=true
  try{
    const memberId=user.value?.user_id
    cart.value[p.id]=previous+n
    await nextTick()
    await waitForSave()
    if(error.value || memberId!==user.value?.user_id || cart.value[p.id]!==previous+n)return
    // The guest watcher previously swallowed storage errors. Confirm persistence before counting success.
    let saved = Boolean(memberId)
    if (!memberId) {
      try { localStorage.setItem('omni:products:cart', JSON.stringify(cart.value)); saved = true } catch {}
    }
    if (saved) trackBehavior('CART_ITEM_ADDED', { product_id: p.id, quantity: n,
      entry_source: panel.value === '상품 상세' ? 'product_detail' : entrySource(),
      cart_scope: memberId ? 'member' : 'guest' })
    if(openCart)await router.push({path:'/',query:{page:'장바구니'}})
    showProductFeedback({id:p.id,text:n+'개 담기',inCart:openCart})
  }finally{adding=false}
}
const validDelivery = computed(() => recipient.value.trim() && /^\d{5}$/.test(postcode.value) && address.value.trim())
const deliveryAddReason = computed(() => {
  if (!recipient.value.trim()) return '이름을 입력해주세요.'
  if (!/^\d{5}$/.test(postcode.value)) return '우편번호를 입력해주세요.'
  if (!address.value.trim()) return '주소를 입력해주세요.'
  if (busy.value || savingAddress.value) return '잠시만 기다려 주세요.'
  return ''
})
const recentAddress = ref(null), recentAddressError = ref(''), saveForLater = ref(false), savingAddress = ref(false)
const placing = ref(false)
const deliveryInput = () => cleanAddress({ recipient: recipient.value, zip: postcode.value, street: address.value, detail: detail.value })
watch([panel, () => user.value?.user_id], async ([page, owner], _, onCleanup) => {
  if (page !== '주문서' || !owner) return
  let cancelled = false
  onCleanup(() => { cancelled = true })
  recentAddressError.value = ''
  try {
    const rows = await fetchRecentAddresses()
    if (!cancelled && owner === user.value?.user_id) recentAddress.value = rows[0] ?? null
  } catch (e) { if (!cancelled) recentAddressError.value = e.message }
})
async function saveDeliveryAddress(value = deliveryInput()) {
  if (!user.value || !validDelivery.value || savingAddress.value) return false
  if (account.value.addresses.some(saved => sameAddress(saved, value))) { toast('이미 저장된 배송지예요.'); return true }
  if (account.value.addresses.length >= 100) { toast('배송지는 최대 100개까지 저장할 수 있어요.'); return false }
  savingAddress.value = true
  const owner = user.value.user_id
  try {
    account.value.addresses.push({ ...value })
    await nextTick()
    await waitForSave()
    if (error.value || owner !== user.value?.user_id) return false
    toast('배송지에 추가했어요. 다음 주문에도 사용할 수 있어요.')
    return true
  } finally { savingAddress.value = false }
}
async function findAddress() {
  if (loading.value) return
  searching.value = loading.value = true
  const container = finder.value
  container.replaceChildren()
  try {
    if (!window.kakao?.Postcode) await new Promise((resolve,reject)=>{
      const script=document.createElement('script')
      const timeout=setTimeout(reject,10000)
      script.src='https://t1.kakaocdn.net/mapjsapi/bundle/postcode/prod/postcode.v2.js'
      script.onload=()=>{clearTimeout(timeout);resolve()}
      script.onerror=()=>{clearTimeout(timeout);reject()}
      document.head.appendChild(script)
    })
    if (!searching.value || finder.value!==container) return
    new window.kakao.Postcode({
      width:'100%',height:'100%',
      oncomplete(data){
        if(!searching.value || finder.value!==container) return
        postcode.value=data.zonecode
        address.value=data.address
        detail.value=''
        manual.value=searching.value=false
        detailField.value.focus()
      }
    }).embed(container)
  } catch {
    if(finder.value===container){
      searching.value=false
      manual.value=true
      toast('주소 검색에 연결하지 못했어요. 직접 입력해 주세요.')
    }
  } finally { loading.value=false }
}
function fillAddress(a, announce = true){
  recipient.value=a.recipient
  postcode.value=a.zip
  address.value=a.street
  detail.value=a.detail
  searching.value = manual.value = false
  if (announce) toast('선택한 배송지를 입력했어요. 받는 분과 주소를 확인해 주세요.')
}
watch([sessionReady,recentKey],()=>{
  recent.value=sessionReady.value?readRecent():[]
},{immediate:true,flush:'post'})
watch([sessionReady,()=>route.fullPath],()=>{
  if(!sessionReady.value)return
  recent.value=readRecent()
  if(panel.value!=='상품 상세')return
  const id=current.value.id
  recent.value=[id,...recent.value.filter(item=>item!==id)].slice(0,12)
  try{localStorage.setItem(recentKey.value,JSON.stringify(recent.value))}catch{}
},{immediate:true,flush:'post'})
watch(()=>user.value?.user_id,()=>{
  recipient.value=postcode.value=address.value=detail.value=''
  recentAddress.value = null
  saveForLater.value = false
  behavior?.setRegion(null)
})
watch([panel, () => user.value?.user_id, () => account.value.addresses[0]], ([page, owner, primary], [previousPage, previousOwner]) => {
  if (page !== '주문서' || !owner) return
  if (previousPage !== page || previousOwner !== owner) {
    recipient.value = postcode.value = address.value = detail.value = ''
    saveForLater.value = false
  }
  if (primary && !searching.value && !recipient.value && !postcode.value && !address.value && !detail.value) {
    fillAddress(primary, false)
  }
})
async function place() {
  if (!user.value) return go('로그인')
  if (!validDelivery.value || !basket.value.length || busy.value || savingAddress.value || placing.value || stockShort.value) return
  placing.value = true
  try {
  const shippingAddress = deliveryInput()
  const checkoutSource = direct.value ? 'direct' : 'cart'
  const shippingRegion = deliveryRegion(shippingAddress.zip)
  if (saveForLater.value && !await saveDeliveryAddress(shippingAddress)) return
  const ordered=basket.value.map(p=>p.id)
  const memberId = user.value.user_id
  const previousOrders = new Set(orders.value.map(order => order.id))
  const purchased = basket.value.map(p => ({ product_id: p.id, quantity: quantities.value[p.id] }))
  await action(direct.value?'direct-checkout':'checkout',{direct:direct.value,address:shippingAddress,
    amount:total.value+shipping.value,method:payMethod.value},'주문 완료')
  // 주문 성공·실패와 관계없이 차감된(또는 부족한) 재고를 다시 받아 목록·상세 표시를 맞춘다.
  refreshStock(ordered)
  if (!error.value && memberId === user.value?.user_id) {
    const created = orders.value.filter(order => !previousOrders.has(order.id))
    if (created.length === 1 && purchased.length === Object.keys(created[0].items).length &&
        purchased.every(item => created[0].items[item.product_id] === item.quantity)) {
      trackBehavior('ORDER_COMPLETED', { entry_source: checkoutSource, order_id: String(created[0].id), items: purchased,
        region_id: shippingRegion, region_source: shippingRegion ? 'delivery_address' : 'unknown', region_is_generated: false })
    }
  }
  if(!error.value) recipient.value=postcode.value=address.value=detail.value=''
  } finally { placing.value = false }
}
// 마이페이지 요청. 주문 취소는 재고를 되돌리므로 해당 주문 상품의 재고를 다시 받는다.
async function accountAction(path,body,next){
  await action(path,body,next)
  if(path!=='claim'||error.value)return
  const order=orders.value.find(o=>o.id===body.order)
  if(order)refreshStock(Object.keys(order.items))
}
// 장바구니·주문서에 들어갈 때마다(서로 오갈 때와 주문 대상 상품이 바뀔 때 포함) 해당 화면 상품의 최신 재고로
// 수량 경고와 결제 버튼을 맞춘다. 수량만 바꿀 때는 다시 받지 않는다.
const stockView=computed(()=>panel.value==='장바구니'||panel.value==='주문서'
  ?panel.value+'|'+Object.keys(quantities.value).join(','):'')
watch(stockView,view=>{
  if(view)refreshStock(Object.keys(quantities.value))
},{immediate:true})
</script>

<template>
  <span class="cartAnnouncement" role="status">{{productFeedback?.text}}</span>
  <div class="shop">
    <header @focusout="e => { if (!homeCategoryRail && !e.currentTarget.contains(e.relatedTarget)) menuOpen = false }">
      <div class="wrap acNav">
        <button v-if="!user" @click="go('회원가입')">회원가입</button>
        <button v-if="!user" @click="go('로그인')">로그인</button>
        <button v-else :disabled="busy" @click="action('logout',{},'home')">로그아웃</button>
        <button @click="go('주문/배송 조회')">주문배송</button>
        <button @click="go('고객센터')">고객센터</button>
        <div class="storeHover" @mouseenter="storeMenuOpen=true" @mouseleave="storeMenuOpen=false" @focusin="storeMenuOpen=true" @focusout="e=>{if(!e.currentTarget.contains(e.relatedTarget))storeMenuOpen=false}" @keydown.esc="storeMenuOpen=false">
          <button type="button" :aria-expanded="storeMenuOpen" @click="openStorePage">엄니도영 매장</button>
          <div v-if="storeMenuOpen" class="storeHoverPanel">
            <p v-if="preferredStore">관심 매장은 <button type="button" class="storeHoverName" @click="openPreferredStore">{{ preferredStore.name }}</button> 입니다.</p>
            <p v-else>관심 매장을 아직 등록하지 않았어요.</p>
            <button type="button" class="storeHoverAction" @click="openStoreLocationMap">매장 위치 찾기</button>
          </div>
        </div>
      </div>
      <div class="wrap top">
        <button class="wordmark" aria-label="엄니도영 홈" @click="browse()">
          <svg viewBox="0 0 44 44" width="40" height="40" aria-hidden="true">
            <path fill="#008566" fill-rule="evenodd" d="M30 4C16-2 2 12 2 28c0 10 7 15 15 15 12 0 22-13 22-26l-7 3C30 31 23 38 17 37 6 35 15 6 27 9Z"/>
            <path fill="#ff781f" d="M36 0Q36 9 44 10Q35 11 32 20Q32 11 24 10Q33 9 36 0"/>
          </svg><span>엄니도영</span>
        </button>
        <form class="search" @submit.prevent="search(query)"
          @focusin="searchFocused=true"
          @focusout="e=>{if(!e.currentTarget.contains(e.relatedTarget))searchFocused=false}"
          @keydown.esc="searchFocused=false">
          <input
            type="search"
            aria-label="상품 검색"
            aria-autocomplete="list"
            aria-controls="product-search-suggestions"
            :aria-expanded="searchFocused && (suggestionsPending || suggestionsFailed || searchSuggestions.length > 0)"
            maxlength="150"
            v-model="query"
            @input="searchFocused=true"
            placeholder="상품명, 브랜드, 카테고리 검색"

          />
          <button aria-label="검색"><Icon name="search" /></button>
          <div v-if="searchFocused && query.trim().length >= 2 && query.trim() !== term.trim() &&
              (suggestionsPending || suggestionsFailed || searchSuggestions.length)"
            id="product-search-suggestions" class="searchSuggestions">
            <p v-if="suggestionsPending" role="status">추천 상품을 찾고 있어요.</p>
            <p v-else-if="suggestionsFailed" role="status">추천 상품을 불러오지 못했어요. 검색은 계속할 수 있어요.</p>
            <template v-else>
              <button v-for="item in searchSuggestions" :key="item.id" type="button"
                @click="search(item.name)">
                <strong>{{ item.name }}</strong><span>{{ item.brand }}</span>
              </button>
            </template>
          </div>
        </form>
        <div class="tools">
          <button aria-label="찜한 상품" @click="browse('찜한 상품')"><Icon name="heart" />찜</button>
          <button aria-label="마이페이지" @click="go('마이페이지')"><Icon name="user" />마이페이지</button>
          <button aria-label="장바구니" @click="show('장바구니')">
            <Icon name="bag" />장바구니<b v-if="count">{{ count }}</b>
          </button>
        </div>
      </div>
      <nav class="wrap">
        <button ref="categoryToggle" type="button" class="all" :class="{active:categoryMenuVisible}"
          :aria-expanded="categoryMenuVisible" aria-controls="shop-categories"
          @click="menuOpen = !categoryMenuVisible" @keydown.down.prevent="focusFirstCategory"
          @keydown.esc="closeCategoryMenu">
          <Icon name="menu" />카테고리
        </button>
        <button :class="{active:showHomeBanner}" @click="browse()">홈</button>
        <button
          v-for="name in listMenus"
          :class="{ active: view === name }"
          :key="name"
          @click="browse(name)"
        >
          {{ name }}
        </button>
        <button @click="show('브랜드관')">브랜드관</button>
        <button v-if="!pausedMenus.has('뷰티 추천')" class="lucky" @click="lucky">뷰티 추천</button>
        <button class="recent" @click="show('최근 본 상품')">최근 본 상품 <Icon name="next"/></button>

      </nav>
      <div v-show="categoryMenuVisible" id="shop-categories" ref="categoryDock" class="wrap categoryDock"
        @keydown.esc="closeCategoryMenu">
        <ShopCategoryMenu v-if="categoryMenuVisible" :rail="homeCategoryRail" @browse="browseCategory" />
      </div>
    </header>
    <div v-if="showHomeBanner" class="carousel">
      <Transition :name="backwards?'back':'forward'">
        <a class="hero" :key="slide" :class="hero[0]" :href="'/?banner='+encodeURIComponent(hero[5])"
          :aria-label="hero[3]+' 기획전 보러가기'" @click.prevent="openBanner(hero[5])">
          <div class="wrap heroContent">
            <div class="heroText">
              <div class="kicker">{{ hero[1] }}</div>
              <h1>{{ hero[2] }}<br />{{ hero[3] }}</h1>
              <p>{{ hero[4] }}</p>
              <span class="heroAction">지금 보러가기 <Icon name="arrow" /></span>
            </div>
          </div>
        </a>
      </Transition>
      <div class="wrap heroControls">
        <div class="pager">
          <button :aria-label="paused?'자동 재생':'일시정지'" @click="paused=!paused">{{paused?'▶':'Ⅱ'}}</button>
          <button aria-label="이전 기획전" @click="moveSlide(-1)">
            <Icon name="prev" />
          </button>
          <span>0{{ slide + 1 }}</span><em>/</em>0{{campaigns.length}}
          <button aria-label="다음 기획전" @click="moveSlide(1)">
            <Icon name="next" />
          </button>
        </div>
      </div>
    </div>
    <div class="wrap body">
<template v-if="!panel">
      <div v-if="view !== 'home'" class="crumb"><button @click="browse()">홈</button> / <CategoryTrail v-if="group>=0" :group="group" :sub="sub" @browse="browse" /><template v-else>{{ view }}</template></div>
      <div class="title">
        <h2 v-if="view === 'home'" class="hotTitle">지금 인기 있는 상품</h2>
        <h2 v-else ref="listHeading" class="productListHeading" tabindex="-1">
          {{ sub||view }}<small>{{ listCount.toLocaleString('ko-KR') }}</small>
        </h2>
        <div class="moods" v-if="view === 'home'">
          <button
            v-for="(_, name) in themes"
            :key="name"
            :aria-pressed="mood === name"
            @click="mood = name"
          >
            {{ name }}
          </button>
        </div>
        <button v-if="view === 'home'" @click="browse('전체 상품')">
          전체보기 <Icon name="next" />
        </button>
        <select v-else aria-label="상품 정렬" v-model="sort">
          <option v-if="activeBanner">추천순</option>
          <option v-if="view === '신상품'">신상품순</option>
          <option v-for="v in ['인기순', '낮은 가격순', '높은 가격순', '할인율순']" :key="v">
            {{ v }}
          </option>
        </select>
      </div>
      <div v-if="chosenSub" class="categoryGrid">
        <button v-for="v in ['',...tools]" :key="v" :aria-pressed="tool===v" @click="tool=v;selectedBrands=[]">{{v||'전체'}}</button>
      </div>
      <div v-else-if="group >= 0" class="categoryGrid">
        <button
          v-for="v in ['', ...categories[group].subs]"
          :key="v"
          :aria-pressed="sub === v"
          @click="browse(view,group,v)"
        >
          {{ v || '전체' }}
        </button>
      </div>
      <section class="brandSelect" v-if="group>=0 && availableBrands.length">
        <div class="brandHeading"><b>브랜드</b><span>총 {{availableBrands.length}}개</span></div>
        <div class="brandChoices" :class="{expanded:expandedBrands}">
          <label v-for="brand in availableBrands" :key="brand">
            <input type="checkbox" :value="brand" v-model="selectedBrands">
            <span :title="shopName(brand)">{{shopName(brand)}}</span>
          </label>
        </div>
        <div class="brandActions">
          <button v-if="availableBrands.length>6" @click="expandedBrands=!expandedBrands" :aria-expanded="expandedBrands">{{expandedBrands?'접기':'더보기'}} ⌄</button>
          <button v-if="selectedBrands.length" @click="selectedBrands=[]">선택 초기화</button>
        </div>
      </section>
      <div class="grid" :aria-busy="productPending || undefined">
        <article v-for="(p, i) in displayedProducts" :key="p.id">
          <button class="card" @click="show('상품 상세', p)">
            <div class="photo">
              <img v-if="p.imageSrc" class="pack" :src="p.imageSrc" alt="" loading="lazy" decoding="async" />
              <b v-if="view === 'home' || view === '랭킹'">{{ String((currentListPage - 1) * productPageSize + i + 1).padStart(2, '0') }}</b>
            </div>
            <div class="cartFeedbackArea">
            <strong>{{ p.brand }}</strong>
            <div class="name">{{ p.name }}</div>
            <div class="price">
              <em v-if="p.sale">{{ p.sale }}%</em>{{ money(p.price) }} <del v-if="p.price < p.list">{{ money(p.list) }}</del>
            </div>
            <span v-if="productFeedback?.id===p.id && !productFeedback.inCart" class="cartAdded" :class="{likeAdded:productFeedback.liked}">
              <Icon v-if="productFeedback.liked" name="heart" />{{productFeedback.text}}
            </span>
            </div>
          </button>
          <button
            class="heart"
            :aria-label="p.name + ' 찜'"
            :aria-pressed="likes.includes(p.id)"
            @click="like(p.id)"
          >
            <Icon name="heart" />
          </button>
          <button v-if="pageRequest && !Number.isInteger(stocks[p.id])" class="quick"
            :disabled="cards.checkingStock.value" @click="cards.checkStock">
            {{ cards.checkingStock.value ? '재고 확인 중' : '재고 다시 확인' }}
          </button>
          <div v-else class="pairBuy"><button class="quick" :aria-label="p.name + ' 담기'" :disabled="!stockLimit(p)" @click="add(p)">
            <Icon name="bag" />담기
          </button><BuyChoice :sold-out="!stockLimit(p)" @cart="add(p,1,true)" @buy="buy(p)" /></div>
        </article>
      </div>
      <p v-if="productPending" role="status">상품을 불러오고 있어요.</p>
      <p v-else-if="productFailed" role="alert">상품을 불러오지 못했어요. <button class="acBtn" @click="retryProducts">다시 시도</button></p>
      <div class="empty" v-else-if="!displayedProducts.length">
        {{ view === '찜한 상품' ? '아직 찜한 상품이 없어요.' : '조건에 맞는 상품이 없어요.'
        }}<button class="primary" @click="browse('전체 상품')">전체 상품 보기</button>
      </div>
      <ProductPagination v-if="view !== 'home' && pageCount > 0"
        :page="currentListPage" :page-count="pageCount" :busy="productPending" @select="selectListPage" />
</template>
<section v-else class="sheet wide" :class="{productPage:panel==='상품 상세'}">
<div class="crumb"><button @click="browse()">홈</button> / <CategoryTrail v-if="panel==='상품 상세'" :group="current.group" :sub="current.sub" @browse="browse" /><template v-else>{{panel}}</template></div>

<h2 v-if="(!accountPages.includes(panel) || ['로그인','고객센터'].includes(panel)) && panel!=='매장 재고 찾기' && panel!=='상품 상세'">{{panel}}</h2>
      <MyPage v-if="accountPages.includes(panel)" :key="panel+(user?.user_id||'')" :page="panel"
        :account="account" :orders="orders" :likes="likes" :count="count" :store="store"
        :current="current" :save-review="saveReview" :user="user" :session-ready="sessionReady" :ask-product="route.query.ask==='1'?current.id:0" :review-product="Number(route.query.review)||0"
        :order-id="Number(route.query.order)||0" :order-source="route.query.from==='claims'?'claims':'orders'" :busy="busy" :error="error"
        @go="go" @detail="(id,from)=>router.push({path:'/',query:{page:'주문 상세',order:id,from}})" @like="like" @store="store=$event" @product="show('상품 상세',$event)"
        @login="login"
        @withdraw="password=>action('withdraw',{password},'home')" @action="accountAction" />
      <SignupForm v-if="panel==='회원가입'" @home="go('로그인')" />
        <div class="brands" v-if="panel==='브랜드관'">
          <button class="row store" v-for="brand in brands.slice(0,limit)" :key="brand" @click="brandShop(brand)"><span class="pack" :style="item.photo" v-for="item in [products.find(p=>p.brand===brand)]" :key="item.id"></span>{{brand}}<Icon name="next"/></button>
        </div>
        <button class="acBtn more" v-if="panel==='브랜드관' && limit<brands.length" @click="limit+=40">브랜드 더 보기</button>
        <template v-if="panel==='최근 본 상품'">
          <p v-if="!recent.length" class="empty">아직 본 상품이 없어요.</p>
          <button class="row store inventory" v-for="p in recent.map(i=>byId[i]).filter(Boolean)" :key="p.id" @click="show('상품 상세',p)">
            <span class="pack" :style="p.photo"></span><span>{{p.brand}} {{p.name}}</span><b>{{money(p.price)}}</b>
          </button>
        </template>
        <div v-if="panel==='뷰티 추천'" class="personal">
          <div><strong>연령대·지역 맞춤 추천</strong><p>연령대와 가까운 매장을 선택해 나에게 맞는 뷰티템을 찾아보세요.</p></div>
          <select aria-label="연령대" v-model="age" @change="lucky">
            <option value="">전체 연령대</option><option v-for="(_,a) in ageGroups" :key="a">{{a}}</option>
          </select>
          <select aria-label="지역" v-model="area" @change="lucky">
            <option value="">전체 지역</option><option v-for="{name:v,i} in branches" :value="i" :key="i">{{v}}</option>
          </select>
        </div>
        <section class="draw"   v-if="panel === '뷰티 추천'">
          <div
            class="pack detail"
            :key="current.id"

            :style="current.photo"
          ></div>
          <div><b>{{age ? age+' 맞춤 뷰티템':'오늘의 뷰티템'}}{{area!==''?' · '+(stores[area]||area)+' 재고 '+(areaStock.data.value?.[current.id] ?? 0)+'개':''}}</b>
          <h3>{{ current.brand }} {{ current.name }}</h3>
          <button class="primary" @click="show('상품 상세', current)">상품 보러가기</button>
          <button class="again" @click="lucky">다른 상품 추천받기</button></div>
        </section>
        <div v-if="panel === '상품 상세'" :key="current.id" class="productDetailLayout" :class="{ purchaseScrolling }">
          <div
            class="pack detail"

            :style="current.photo"
          ></div>
          <div class="info"><button class="brandLink" @click="brandShop(current.brand)">{{ current.brand }}<Icon name="next" /></button>
          <div class="cartFeedbackArea">
          <h3>{{ current.name }}</h3>
          <div v-if="ratingScore(current)" class="productRating" :aria-label="`상품 평점 5점 만점에 ${ratingScore(current)}점`">
            ★ <strong>{{ ratingScore(current).toFixed(1) }}</strong> <span>상품 평점 · 만족도 {{ current.rating }}%</span>
          </div>
          <div class="productCounts">
            <button type="button" class="reviewJump" aria-controls="product-reviews" :disabled="disclosureState !== 'ready'" @click="productReviews?.openReviews()">
              리뷰 <strong>{{reviewCount(stats[current.id]||current)}}</strong>
            </button>
            <span>♡ 좋아요 <strong>{{Number((stats[current.id]||current).likes||0).toLocaleString()}}</strong></span>
          </div>
          <div class="price unitPrice"><span>상품 단가</span>
            <em v-if="current.sale">{{ current.sale }}%</em>{{ money(current.price) }} <del v-if="current.price < current.list">{{ money(current.list) }}</del>
          </div>
          <span v-if="productFeedback?.id===current.id && !productFeedback.inCart" class="cartAdded" :class="{likeAdded:productFeedback.liked}">
            <Icon v-if="productFeedback.liked" name="heart" />{{productFeedback.text}}
          </span>
          </div>
          <div v-if="benefitBadges(current).length" class="benefitBadges">
            <span v-for="badge in benefitBadges(current)" :key="badge">{{ badge }}</span>
          </div>
          <button class="row branch" @click="preferredStore ? openPreferredStore() : show('매장 재고 찾기')">
            {{ preferredStore ? preferredStore.name + ' · ' + myStoreLabel : '관심 매장을 확인하고 재고 보기' }} <Icon name="next" />
          </button>
          <dl class="purchaseSummary">
            <div><dt>수량</dt><dd class="step">
              <button aria-label="수량 감소" :disabled="qty <= 1" @click="qty--">−</button>{{qty}}개
              <button aria-label="수량 증가" :disabled="qty >= stockLimit(current)" @click="qty++">+</button>
            </dd></div>
            <div><dt>상품 합계</dt><dd><strong>{{money(qty * current.price)}}</strong></dd></div>
          </dl>
          <div class="actions">
            <button
              :aria-pressed="likes.includes(current.id)"
              aria-label="찜하기"
              @click="like(current.id)"
            >
              <Icon name="heart" />
            </button>
            <button class="primary" :disabled="!stockLimit(current)" @click="add(current, qty)">담기</button>
            <BuyChoice :sold-out="!stockLimit(current)" @buy="buy(current, qty)" @cart="add(current, qty, true)" />
          </div>
        </div>
        <div class="productDetailContent">
        <section v-if="disclosureState === 'ready' && detailImages.length" class="productDetailImages">
          <h3>상품 상세 이미지</h3>
          <img v-for="(src, index) in detailImages" :key="src" :src="src" style="display: block; width: 100%; height: auto"
            :alt="`${current.name} 상세 이미지 ${index + 1}`" loading="lazy" decoding="async" />
        </section>
        <ProductDisclosure :info="disclosure" :state="disclosureState" @retry="detailStats(current.id)" />
        <template v-if="disclosureState === 'ready'">
          <ProductReviews :key="'reviews-'+current.id" ref="productReviews" :product="current" :notice="reviewNotice" @write="writeReview(current)" />
          <ProductQuestions :key="'questions-'+current.id" :product="current" @ask="askAbout(current)" />
        </template>
        <ProductGuide />
        </div>
        </div>
        <RelatedProducts v-if="panel === '상품 상세'" :key="current.id" :product="current" :account="account" @select="show('상품 상세',$event)" />
        <template v-if="panel === '매장 재고 찾기'">
          <p v-if="inventory.loading.value" role="status">매장 목록을 불러오는 중입니다.</p>
          <p v-else-if="inventory.failed.value" role="alert">
            매장 목록을 불러오지 못했어요. <button class="acBtn" @click="inventory.retry">다시 시도</button>
          </p>
          <p v-else-if="!inventoryBranches.length" role="status">등록된 매장이 없어요.</p>
          <template v-else>
          <div class="stockFilters">
            <label>지역 선택<select v-model="region" @change="selectRegion">
              <option v-for="name in inventoryRegions" :key="name">{{ name }}</option>
            </select></label>
            <label v-if="region === '경기'">시 선택<select v-model="city" @change="selectCity">
              <option value="">경기 전체</option>
              <option v-for="name in gyeonggiCities" :key="name">{{ name }}</option>
            </select></label>
            <label>매장명 또는 매장 코드
              <span class="stockSearchField">
                <input type="search" v-model="branch" maxlength="100" placeholder="선택한 지역에서 검색">
                <Icon name="search"/>
              </span>
            </label>
            <label>매장 선택<select v-model="selectedBranch" aria-label="매장 선택" :disabled="!storeList.length">
              <option v-if="selectedBranch === ''" value="" disabled>
                {{ storeList.length ? '매장을 선택해 주세요' : '검색 결과가 없어요' }}
              </option>
              <option v-for="{displayName,code} in storeList" :key="code" :value="code">{{displayName}} ({{code}})</option>
            </select></label>
            <label>카테고리<select aria-label="재고 카테고리" v-model="stockGroup"><option :value="-1">전체 카테고리</option><option v-for="(c,i) in categories" :key="c.name" :value="i">{{c.name}}</option></select></label>
          </div>
          <p v-if="storeStock.loading.value" role="status">선택한 매장의 재고를 조회 중입니다.</p>
          <p v-else-if="storeStock.failed.value" role="alert">
            선택한 매장의 재고를 불러오지 못했어요. <button class="acBtn" @click="storeStock.retry">다시 시도</button>
          </p>
          <details v-if="inventoryStore" ref="rankBox" class="rankBox">
            <summary>{{inventoryStore.displayName}} 인기 상품 <strong>TOP 6</strong><Icon name="next"/></summary>
            <div class="rankRows">
              <button class="row store inventory" v-for="(p,i) in rankedItems" :key="p.id" @click="selectRank(p)">
                <b>{{i+1}}</b><span class="pack" :style="p.photo"></span>
                <span>{{p.name}}</span><b>{{stockLabel(storeStock.data.value, p.id)}}</b>
              </button>
            </div>
          </details>
          <div class="chips" id="stockControls">
            <button :class="{ selected: byStore }" :aria-pressed="byStore" @click="byStore = true">상품별 재고</button>
            <button :class="{ selected: !byStore }" :aria-pressed="!byStore" @click="byStore = false">매장별 재고</button>
          </div>
          <label>상품 검색
            <span class="stockSearchField">
              <input type="search" v-model="stockSearch" maxlength="150" placeholder="상품명 또는 브랜드">
              <Icon name="search"/>
            </span>
          </label>
          <p v-if="stockProductPending" role="status">상품을 검색하고 있어요.</p>
          <p v-else-if="stockProductFailed" role="alert">상품 검색에 실패했어요. <button class="acBtn" @click="retryStockProducts">다시 시도</button></p>
          <template v-if="byStore">
            <p v-if="!inventoryStore">재고를 확인할 매장을 선택해 주세요.</p>
            <template v-else>
            <h3>{{inventoryStore.displayName}}</h3>
            <div ref="stockRows" class="stockRows" tabindex="0" aria-label="전체 상품 재고">
            <button
              class="row store inventory"
              v-for="p in stockSearch ? stockItems : stockItems.slice(0,limit)"
              :key="p.id"
              @click="show('상품 상세', p)"
            >
              <span class="pack" :style="p.photo"></span>
              <span>{{ p.brand }} {{ p.name }}</span
              ><b>{{ stockLabel(storeStock.data.value, p.id, '개') }}</b>
            </button>
            <button v-if="stockSearch && moreStockProducts && !stockProductPending && !stockProductFailed" class="acBtn stockMore" @click="loadMoreStockProducts">더 보기</button>
            <button v-else-if="!stockSearch && limit<stockItems.length" class="acBtn stockMore" @click="limit+=40">더 보기</button>
            </div>
            <p v-if="!stockItems.length">검색한 상품이 없어요.</p>
            </template>
          </template>
          <template v-else>
            <div v-if="stockItems.length" class="stockProductPicker">
              <select v-model="current" aria-label="재고 조회 상품" @change="stockSearch = ''">
                <option v-for="p in stockItems" :value="p" :key="p.id">
                  {{ p.brand }} · {{ p.name }}
                </option>
              </select>
              <RouterLink :to="{path:'/', query:{page:'상품 상세', id:current.id}}">상품 상세 보기</RouterLink>
            </div>
            <p v-else-if="!stockProductPending && !stockProductFailed">검색한 상품이 없어요.</p>
            <button v-if="moreStockProducts && !stockProductPending && !stockProductFailed" class="acBtn" @click="loadMoreStockProducts">상품 검색 결과 더 보기</button>
            <template v-if="stockItems.some((p) => p.id === current.id)">
              <p v-if="productStock.loading.value" role="status">상품의 매장별 재고를 조회 중입니다.</p>
              <p v-else-if="productStock.failed.value" role="alert">
                상품의 매장별 재고를 불러오지 못했어요. <button class="acBtn" @click="productStock.retry">다시 시도</button>
              </p>
              <template v-if="stockStores.length">
                <label class="stockStoreSort">정렬
                  <select v-model="stockStoreSort">
                    <option value="code">매장 코드순</option>
                    <option value="quantity">재고 많은 순</option>
                  </select>
                </label>
                <div class="storeStockRows">
                  <button
                    v-for="b in stockStores.slice(0,limit)"
                    :key="b.code"
                    class="row store"
                    :class="{ chosen: inventoryCode === b.code }"
                    @click="inventoryCode = b.code"
                  >
                    <span>{{ b.displayName }} {{ inventoryCode === b.code ? '✓' : '' }}</span
                    ><b>{{ stockLabel(productStock.data.value, b.code) }}</b>
                  </button>
                  <button class="acBtn stockMore" v-if="limit<stockStores.length" @click="limit+=40">매장 더 보기</button>
                </div>
              </template>
              <p v-else>해당 매장이 없어요.</p>
            </template>
          </template>
          <section v-if="userLocation || inventoryStore" id="store-location-map" class="storeMap" aria-labelledby="store-location-title">
            <h3 id="store-location-title">내 위치와 매장 위치</h3>
            <p v-if="userLocation" role="status">{{ resolvingLocationAddress ? '동 단위 위치를 확인하고 있어요.' : userLocationAddress || '동 단위 주소를 확인하지 못했어요.' }}<small v-if="userLocation.accuracy"> · GPS 오차 반경 약 {{ Math.round(userLocation.accuracy) }}m</small></p>
            <p v-if="inventoryStore">{{ inventoryStore.displayName }} · {{ inventoryStore.address }}</p>
            <a v-if="inventoryStore" class="acBtn" :href="'/assets/offline_store.html?warehouse_id=' + encodeURIComponent(inventoryStore.code)">3D 매장 열기</a>
            <StoreLocationMap :store="inventoryStore" :user-location="userLocation" :user-location-address="userLocationAddress" :focus-request="mapFocusRequest" :focus-target="mapFocusTarget" />
          </section>
          <section v-if="byStore || stockItems.some(p => p.id === current.id)" class="nearbyStock" aria-labelledby="nearby-stores">
            <div class="row">
              <h3 id="nearby-stores" ref="nearbyHeading" tabindex="-1">가까운 매장 찾기</h3>
              <button class="acBtn" :disabled="locating" @click="useCurrentLocation">
                <Icon name="pin"/>
                {{ locating ? '위치 확인 중…' : userLocation ? '내 위치 다시 확인' : '내 위치로 찾기' }}
              </button>
            </div>
            <p v-if="!byStore" class="nearbyNote">{{ current.name }} 재고 보유 매장</p>
            <p v-if="locationError" role="status">{{ locationError }}</p>
            <template v-if="userLocation && (byStore || productStock.data.value)">
              <p v-if="nearbyStores.length" class="nearbyNote" role="status">내 위치 기준 직선거리</p>
              <ul v-if="nearbyStores.length">
                <li v-for="b in nearbyStores" :key="b.code" class="row">
                  <div>
                    <strong>{{ b.displayName }}</strong>
                    <small>{{ formatDistance.format(b.distance) }} km<span v-if="b.stock !== null"> · 재고 {{ b.stock }}개</span></small>
                  </div>
                  <div class="nearbyActions">
                    <button v-if="b.code" type="button" class="acBtn" @click="showNearbyStore(b)">매장 위치 확인</button>
                    <button v-if="b.code" type="button" class="acBtn registerStore" :disabled="busy" @click="confirmStore(b.code)">관심매장으로 등록</button>
                  </div>
                </li>
              </ul>
              <p v-else role="status">이 상품의 재고를 보유한 매장이 없어요.</p>
            </template>
          </section>
          </template>
        </template>
        <template v-if="panel === '장바구니' || panel === '주문서'">
          <div v-if="!basket.length" class="empty">
            <h3>장바구니가 비어 있어요.</h3><p>지금 인기 있는 상품부터 둘러보세요.</p>
            <button class="primary" @click="browse('전체 상품')">제품 둘러보기</button><button v-if="!pausedMenus.has('랭킹')" class="acBtn" @click="browse('랭킹')">인기 상품 보기</button>
          </div>
          <template v-else>
            <div v-for="p in basket" :key="p.id" class="line">
              <RouterLink v-if="panel === '장바구니'" class="pack mini cartProductLink" :style="p.photo"
                :to="{path:'/',query:{page:'상품 상세',id:p.id}}" :aria-label="p.name + ' 상세 보기'" />
              <div v-else class="pack mini" :style="p.photo"></div>
              <div>
                <div class="cartFeedbackArea">
                  <RouterLink v-if="panel === '장바구니'" class="cartProductLink"
                    :to="{path:'/',query:{page:'상품 상세',id:p.id}}">{{ p.brand }} {{ p.name }}</RouterLink>
                  <template v-else>{{ p.brand }} {{ p.name }}</template>
                  <div class="itemAmount"><span>{{money(p.price)}} × {{quantities[p.id]}}개</span><b>{{money(p.price * quantities[p.id])}}</b></div>
                  <span v-if="panel==='장바구니' && productFeedback?.inCart && productFeedback.id===p.id" class="cartAdded">{{productFeedback.text}}</span>
                </div>
                <div v-if="panel === '장바구니'" class="step">
                  <button :disabled="cart[p.id] <= 1" @click="cart[p.id]--">−</button>{{ cart[p.id]
                  }}<button :disabled="cart[p.id] >= stockLimit(p)" @click="cart[p.id]++">+</button>
                </div>
                <span v-else> · {{ quantities[p.id] }}개</span>
                <small v-if="quantities[p.id] > stockLimit(p)" class="stockWarn" role="alert">{{ stockLimit(p) ? '재고 ' + stockLimit(p) + '개 남음 · 수량을 줄여 주세요' : '품절 · 장바구니에서 삭제해 주세요' }}</small>
              </div>
              <button
                v-if="panel === '장바구니'"
                :aria-label="p.name + ' 삭제'"
                @click="delete cart[p.id]"
              >
                <Icon name="close" />
              </button>
            </div>
            <p class="row">
              배송비 (3만원 이상 무료)<b>{{ money(shipping) }}</b>
            </p>
            <h3 class="row">
              합계<strong>{{ money(total + shipping) }}</strong>
            </h3>
            <button v-if="panel === '장바구니'" class="primary" :disabled="stockShort" @click="go(user?'주문서':'로그인')">{{user?'주문하기':'로그인 후 주문하기'}}</button>
            <form v-else @submit.prevent="place">
              <section class="deliveryChoices" aria-labelledby="delivery-choice-title">
                <h3 id="delivery-choice-title">어디로 보내드릴까요?</h3>
                <p>배송지 우편번호로 출고 권역을 정해요. 주문 전 주소를 확인해 주세요.</p>
                <template v-if="recentAddress">
                  <h4><span>최근 주문에 사용한 배송지</span></h4>
                  <div class="deliveryCard deliveryCardWhite">
                    <span><strong>{{recentAddress.recipient}}</strong><small>{{recentAddress.zip}} · {{recentAddress.street}} {{recentAddress.detail}}</small></span>
                    <button type="button" class="acBtn" @click="fillAddress(recentAddress)">이 배송지 사용하기</button>
                  </div>
                </template>
                <p v-if="recentAddressError" role="status">{{recentAddressError}}</p>
                <h4 v-if="account.addresses.length"><span>저장된 배송지</span></h4>
                <div v-for="(a,i) in account.addresses" :key="'saved-'+i" class="deliveryCard deliveryCardWhite">
                  <span><strong>{{a.recipient}}{{i===0?' · 기본 배송지':''}}</strong><small>{{a.zip}} · {{a.street}} {{a.detail}}</small></span>
                  <button type="button" class="acBtn" @click="fillAddress(a)">이 배송지 사용하기</button>
                </div>
                <div class="newDeliveryInput">
                  <h4><span>배송지 새로 입력하기</span></h4>
                  <label
                    >받는 분<input v-model="recipient" class="deliveryTextInput" required maxlength="30" placeholder="이름 입력"
                  /></label>
                  <label for="zip">배송지</label>
                  <div class="zipRow">
                    <input id="zip" v-model="postcode" :readonly="!manual" inputmode="numeric" placeholder="우편번호" maxlength="5" pattern="[0-9]{5}" required />
                    <button type="button" @click="searching ? searching=false : findAddress()">{{searching?'검색 닫기':'주소 검색'}}</button>
                  </div>
                  <section v-show="searching">
                    <p v-if="loading">주소 검색을 불러오는 중입니다.</p>
                    <div ref="finder" class="postcodeBox"></div>
                  </section>
                  <input aria-label="기본주소" v-model="address" :readonly="!manual" required maxlength="120" placeholder="도로명 또는 지번 주소"/>
                  <input aria-label="상세주소" ref="detailField" v-model="detail" class="deliveryTextInput" maxlength="100" placeholder="상세주소 (동·호수 등, 선택)"/>
                  <div class="saveDelivery">
                    <label><input type="checkbox" v-model="saveForLater" />이 배송지를 다음에도 사용하기</label>
                    <span class="deliveryAddWrap" :tabindex="deliveryAddReason ? 0 : -1" :aria-describedby="deliveryAddReason ? 'delivery-add-hint' : undefined">
                      <span v-if="deliveryAddReason" id="delivery-add-hint" class="deliveryAddTooltip" role="status">{{ deliveryAddReason }}</span>
                      <button type="button" class="acBtn" :disabled="!validDelivery||busy||savingAddress" @click="saveDeliveryAddress()">배송지에 추가</button>
                    </span>
                  </div>
                </div>
              </section>
              <fieldset class="payMethods">
                <legend>결제수단 <small>모의 결제 · 실제로 결제되지 않아요</small></legend>
                <label v-for="m in payMethods" :key="m"><input type="radio" name="payMethod" :value="m" v-model="payMethod" />{{ m }}</label>
              </fieldset>
              <button class="primary" :disabled="busy||savingAddress||placing||!validDelivery||stockShort">
                {{ money(total + shipping) }} 결제하기
              </button>
            </form>
          </template>
        </template>
        <template v-if="panel === '주문 완료'">
          <h3>주문이 완료됐어요.</h3>
          <p v-if="orders.length">주문번호 <strong class="orderNo">{{orderLabel(orders[0]).number}}</strong></p>
          <p v-if="orders[0]?.payment">{{ orders[0].payment.method }} 모의 결제 승인 · 승인번호 <strong>{{ orders[0].payment.approval }}</strong></p>
          <p>실제 결제는 이뤄지지 않는 모의 결제입니다.</p>
          <button class="primary" @click="go('주문/배송 조회')">주문 내역 보기</button>
        </template>
        <p v-if="notice" role="status">{{ notice }}</p>
</section>
      <button class="toTop" v-if="topVisible" @click="toTop" aria-label="맨 위로">▲ TOP</button>
      <footer v-if="!showHomeBanner">엄니도영</footer>
    </div>
    <ShopFooter v-if="showHomeBanner" />
<div v-if="notice && !panel" role="status">{{notice}}</div>
  </div>
</template>
