<script setup>
import { ref, computed, watch, onUnmounted } from 'vue'
import {useRoute,useRouter} from 'vue-router'
const route=useRoute(),router=useRouter()
import { searchProducts } from '../services/search'
import SignupForm from './SignupForm.vue'
import Icon from '../components/ShopIcon.vue'
import { products, stores, campaigns, categories } from '../services/catalog'
import '../styles/shop.css'
import '../styles/play.css'

const money = (n) => n.toLocaleString('ko-KR') + '원'
const validId = id => Number.isInteger(id) && Boolean(products[id])
const validItems = items => items && typeof items === 'object' && !Array.isArray(items) &&
  Object.entries(items).every(([id,n]) => validId(Number(id)) && String(Number(id)) === id && Number.isInteger(n) && n > 0 && n <= 20)
function saved(key, fallback) {
  const state = ref(fallback)
  try {
    const value = JSON.parse(localStorage.getItem('omni:' + key))
    if (key === 'store' && Number.isInteger(value) && stores[value]) state.value = value
    if (key === 'cart' && validItems(value)) state.value = value
    if (Array.isArray(value)) {
      if (key === 'likes' || key === 'recent') state.value = value.filter(validId)
      if (key === 'orders') state.value = value.filter(o => validItems(o?.items) && Number.isFinite(o.amount))
    }
  } catch {}
  watch(
    state,
    (v) => {
      try {
        localStorage.setItem('omni:' + key, JSON.stringify(v))
      } catch {}
    },
    { deep: true },
  )
  return state
}
const likes = saved('likes', []),
  cart = saved('cart', {}),
  orders = saved('orders', [])
const store = saved('store', 0)
const slide = ref(0),
  hero = computed(() => campaigns[slide.value])
const recent = saved('recent', [])
const brands = [...new Set(products.map(p=>p.brand))]
function brandShop(name){
  router.push({path:'/',query:{list:name,brand:name}})
}
const lookup = ref(''),
  byStore = ref(false)
const mood = ref('전체')
const themes = {
  전체: [22, 0, 24, 23, 3, 25, 26, 2, 4, 7],
  립: [22, 27, 1, 16],
  색조: [23, 25, 26, 29, 8],
  패치: [24, 28],
  스킨케어: [0, 2, 6, 13, 14],
  '헤어·바디': [4, 9, 15, 18, 19],
  '향수·네일': [7, 11, 20, 21],
}
const picks = computed(() => themes[mood.value].map((id) => products[id]))
function checkStock(value = '') {
  show('매장 재고 찾기',current.value,value)
}
const ageGroups = {
  '10대':[24,28,22,1,3,29,23],
  '20대':[22,23,25,26,0,1,27,3],
  '30대':[0,2,3,6,16,25,7],
  '40대':[2,0,13,14,6,3,8],
  '50대 이상':[13,6,0,14,3,4,7],
}
const age=ref(''), area=ref('')
function lucky(){
  const pool=products.filter(p=>(!age.value || ageGroups[age.value].includes(p.id)) &&
    (area.value==='' || p.stock[area.value]>0))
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
const menu = computed(()=>panel.value==="카테고리"),
  panel = ref(''),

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
const rank = (p) => (themes.전체.includes(p.id) ? themes.전체.indexOf(p.id) : 100 + p.id)
const searchIds = ref(null)
const searchStatus = ref('')
watch(term, async (keyword, _, cleanup) => {
  searchIds.value = null
  searchStatus.value = ''
  if (!keyword) return
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 10000)
  let stale = false
  cleanup(() => {
    stale = true
    clearTimeout(timer)
    controller.abort()
  })
  searchStatus.value = 'loading'
  try {
    const ids = await searchProducts(keyword, controller.signal)
    if (!stale) {
      searchIds.value = ids
      searchStatus.value = ''
    }
  } catch {
    if (!stale) searchStatus.value = 'fallback'
  } finally {
    clearTimeout(timer)
  }
})
const listing = computed(() => {
  const list = products.filter(
    (p) =>
      (group.value < 0 || p.group === group.value) &&
      (!sub.value || p.sub === sub.value) &&
      (!route.query.brand || p.brand === route.query.brand) &&
      (!term.value || (searchStatus.value === 'fallback'
        ? match(p, term.value)
        : searchIds.value?.has(p.id))) &&
      (view.value !== '찜한 상품' || likes.value.includes(p.id)),
  )
  if (view.value === '랭킹' && sort.value === '인기순') list.sort((a, b) => rank(a) - rank(b))
  if (view.value === '신상품' && sort.value === '신상품순') list.reverse()
  if (sort.value === '낮은 가격순') list.sort((a, b) => a.price - b.price)
  if (sort.value === '높은 가격순') list.sort((a, b) => b.price - a.price)
  if (sort.value === '할인율순') list.sort((a, b) => b.sale - a.sale)
  return list
})
const basket = computed(() => products.filter((p) => cart.value[p.id]))
const count = computed(() => Object.values(cart.value).reduce((a, b) => a + b, 0))
const total = computed(() => basket.value.reduce((n, p) => n + p.price * cart.value[p.id], 0))
const shipping = computed(() => (total.value >= 30000 ? 0 : 3000))
const stations = [
  ['강남역',37.49794,127.02762],['성수역',37.54458,127.05596],
  ['홍대입구역',37.55719,126.92447],['잠실역',37.5133,127.1001],
  ['명동역',37.56095,126.98638],['합정역',37.54958,126.91399]
]
const station = computed(()=>stations[store.value])
const coordinates = computed(() => station.value.slice(1).join(','))
const rankBox=ref()
const stockGroup=ref(-1)
const categoryItems = computed(() => products.filter(p => stockGroup.value < 0 || p.group === stockGroup.value))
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
const stockItems = computed(() => categoryItems.value.filter(p => match(p, stockSearch.value)))
const stockRows = ref()
watch([store, stockItems], () => {
  if (stockRows.value) stockRows.value.scrollTop = 0
})
watch(stockItems, (items) => {
  if (panel.value !== '매장 재고 찾기') return
  if (items.length && !items.some((p) => p.id === current.value.id)) current.value = items[0]
})
const storeList = computed(() =>
  stores.map((name, i) => ({ name, i })).filter((b) => b.name.includes(branch.value.trim())),
)
function browse(name = 'home', i = -1, child = '', q = '') {
  router.push({path:'/',query:name==='home'?{}:{list:name,group:i>=0?i:undefined,sub:child||undefined,q:q||undefined}})
}
function show(page,p=current.value,value=''){
  router.push({path:'/',query:{page,id:p.id,lookup:value||undefined,mode:page==="매장 재고 찾기" && panel.value==="상품 상세"?"product":undefined}})
}
watch(()=>route.fullPath,()=>{
  const params = Object.fromEntries(Object.entries(route.query).filter(([, value]) => typeof value === 'string'))
  const name=params.list||'home',i=Number(params.group??-1),child=params.sub||'',q=params.q||''
  searching.value=false
  age.value=Object.hasOwn(ageGroups,params.age)?params.age:''
  area.value=stores[Number(params.area)]?params.area:''
  panel.value=params.page||''
  notice.value=''
  current.value=products[Number(params.id)]||products[0]
  view.value = name
  group.value = categories[i]?i:-1
  sub.value = child
  query.value = term.value = q
  sort.value = name === '세일' ? '할인율순' : name === '신상품' ? '신상품순' : '인기순'
  if(panel.value==='상품 상세'){
    qty.value=1
    recent.value=[current.value.id,...recent.value.filter(id=>id!==current.value.id)].slice(0,12)
  }
  if(panel.value==='매장 재고 찾기'){
    stockGroup.value=-1
    byStore.value=params.mode!=='product'
    branch.value=stockSearch.value=''
    const value=String(params.lookup||'')
  const input = value.trim()
  if (input && stores.some((name) => name.includes(input))) {
    byStore.value = true
    store.value = stores.findIndex((name) => name.includes(input))
  } else stockSearch.value = input
}
  window.scrollTo(0,0)
},{immediate:true})
function search(q) {
  q = q.trim()
  browse(q ? '“' + q + '” 검색 결과' : '전체 상품', -1, '', q)
}
function like(id) {
  likes.value = likes.value.includes(id) ? likes.value.filter((x) => x !== id) : [...likes.value, id]
}
let timer
function toast(s) {
  notice.value = s
  clearTimeout(timer)
  timer = setTimeout(() => (notice.value = ''), 2200)
}
onUnmounted(() => clearTimeout(timer))
function add(p, n = 1) {
  if ((cart.value[p.id] || 0) + n > 20) return toast('상품별 최대 20개까지 담을 수 있어요.')
  cart.value[p.id] = (cart.value[p.id] || 0) + n
  if (panel.value) show('장바구니')
  else toast('장바구니에 담았어요.')
}
const validDelivery = computed(() => recipient.value.trim() && /^\d{5}$/.test(postcode.value) && address.value.trim())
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
function place() {
  if (!validDelivery.value || !count.value) return
  orders.value.unshift({
    date: new Date().toLocaleString('ko-KR'),
    items: { ...cart.value },
    amount: total.value + shipping.value,
    cancelled: false,
  })
  cart.value = {}
  recipient.value = postcode.value = address.value = detail.value = ''
  manual.value=location.protocol==='file:'
  show('주문 완료')
}
</script>

<template>
  <div class="shop">
    <header>
      <div class="wrap top">
        <button class="wordmark" aria-label="엄니도영 홈" @click="browse()">
          <svg viewBox="0 0 44 44" width="40" height="40" aria-hidden="true">
            <path fill="#008566" fill-rule="evenodd" d="M30 4C16-2 2 12 2 28c0 10 7 15 15 15 12 0 22-13 22-26l-7 3C30 31 23 38 17 37 6 35 15 6 27 9Z"/>
            <path fill="#ff781f" d="M36 0Q36 9 44 10Q35 11 32 20Q32 11 24 10Q33 9 36 0"/>
          </svg><span>엄니도영</span>
        </button>
        <form class="search" @submit.prevent="search(query)">
          <input
            type="search"
            aria-label="상품 검색" maxlength="80"
            v-model="query"
            placeholder="상품명, 브랜드, 카테고리 검색"

          />
          <button aria-label="검색"><Icon name="search" /></button>
        </form>
        <div class="tools">
          <button aria-label="회원가입" @click="show('회원가입')"><Icon name="join" />회원가입</button>
          <button aria-label="찜한 상품" @click="browse('찜한 상품')"><Icon name="heart" />찜</button>
          <button aria-label="주문 내역" @click="show('주문 내역')"><Icon name="user" />주문내역</button>
          <button aria-label="장바구니" @click="show('장바구니')">
            <Icon name="bag" />장바구니<b v-if="count">{{ count }}</b>
          </button>
        </div>
      </div>
      <nav class="wrap">
        <button class="all" :class="{active:menu}" @click="show('카테고리')" >
          <Icon name="menu" />카테고리
        </button>
        <button :class="{active:!panel && view==='home'}" @click="browse()">홈</button>
        <button
          v-for="name in ['전체 상품', '랭킹', '신상품', '세일']"
          :class="{ active: view === name }"
          :key="name"
          @click="browse(name)"
        >
          {{ name }}
        </button>
        <button @click="show('브랜드관')">브랜드관</button>
        <button class="lucky" @click="lucky">뷰티 추천</button>
        <button class="recent" @click="show('최근 본 상품')">최근 본 상품 <Icon name="next"/></button>

      </nav>
    </header>
    <div class="wrap body">
<template v-if="!panel">
      <template v-if="view === 'home'">
        <div class="playground">
          <div class="carousel"><Transition :name="backwards?'back':'forward'">
          <section class="hero" :key="slide" :class="hero[0]" aria-label="브랜드 기획전">
            <div class="heroText">
              <div class="kicker">{{ hero[1] }}</div>
              <h1>
                <i>{{ hero[2] }}</i
                ><br />{{ hero[3] }}
              </h1>
              <p>{{ hero[4] }}</p>
              <button @click="slide===0 ? browse('세일') : hero[0]==='gloss' ? show('상품 상세',products[22]) : search(hero[5])">지금 보러가기 <Icon name="arrow" /></button>
            </div>
            </section></Transition>
            <div class="pager">
              <button :aria-label="paused?'자동 재생':'일시정지'" @click="paused=!paused">{{paused?'▶':'Ⅱ'}}</button>
              <button aria-label="이전 기획전" @click="moveSlide(-1)">
                <Icon name="prev" />
              </button>
              <span>0{{ slide + 1 }}</span
              ><em>/</em>0{{campaigns.length}}
              <button aria-label="다음 기획전" @click="moveSlide(1)">
                <Icon name="next" />
              </button>
            </div>
          </div>
          <section class="finder">
            <button class="location" @click="checkStock()">
              <span class="shopArt"></span>
              <span><strong>매장 재고 찾기</strong><small>방문 전, 원하는 상품이 있는지 확인하세요</small></span>
            </button>
            <form @submit.prevent="checkStock(lookup)">
               <input type="search" v-model="lookup" aria-label="매장 재고 검색" placeholder="상품명 또는 매장명 입력"/>
               <button aria-label="재고 검색">재고 조회 <Icon name="search"/></button>
            </form>
            <button class="myStore" @click="checkStock(stores[store])">
              <span><small>관심 매장 · {{stores[store]}}</small><strong>립글로우 02 <em>{{products[22].stock[store] ? products[22].stock[store]+'개 남음':'품절'}}</em></strong></span>
              <Icon name="next"/>
            </button>
          </section>
        </div>
      </template>
      <div v-else class="crumb"><button @click="browse()">홈</button> / {{ view }}</div>
      <div class="title">
        <h2 v-if="view === 'home'" class="hotTitle">지금 인기 있는 상품</h2>
        <h2 v-else>
          {{ view }}<small v-if="view !== 'home'">{{ listing.length }}</small>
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
          <option v-if="view === '신상품'">신상품순</option>
          <option v-for="v in ['인기순', '낮은 가격순', '높은 가격순', '할인율순']" :key="v">
            {{ v }}
          </option>
        </select>
      </div>
      <div v-if="group >= 0" class="chips">
        <button
          v-for="v in ['', ...categories[group].subs]"
          :key="v"
          :class="{ selected: sub === v }"
          @click="browse(view,group,v)"
        >
          {{ v || '전체' }}
        </button>
      </div>
      <p v-if="searchStatus === 'loading'" role="status">상품을 검색하고 있어요.</p>
      <p v-if="searchStatus === 'fallback'" role="status">검색 서버에 연결할 수 없어 기본 상품 목록에서 검색했어요.</p>
      <div class="grid">
        <article v-for="(p, i) in view === 'home' ? picks : listing" :key="p.id">
          <button class="card" @click="show('상품 상세', p)">
            <div class="photo">
              <div class="pack" :class="{ pop: p.pop, soft: p.soft }" :style="p.photo"></div>
              <b v-if="view === 'home' || view === '랭킹'">{{ String(i + 1).padStart(2, '0') }}</b>
            </div>
            <strong>{{ p.brand }}</strong>
            <div class="name">{{ p.name }}</div>
            <div class="price">
              <em>{{ p.sale }}%</em>{{ money(p.price) }} <del>{{ money(p.list) }}</del>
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
          <button class="quick" :aria-label="p.name + ' 담기'" @click="add(p)">
            <Icon name="bag" />담기
          </button>
        </article>
      </div>
      <div class="empty" v-if="!listing.length && searchStatus !== 'loading'" >
        {{ view === '찜한 상품' ? '아직 찜한 상품이 없어요.' : '조건에 맞는 상품이 없어요.'
        }}<button class="primary" @click="browse('전체 상품')">전체 상품 보기</button>
      </div>
</template>
<section v-else class="sheet" :class="{wide:['상품 상세','최근 본 상품','브랜드관','뷰티 추천','매장 재고 찾기'].includes(panel),productPage:panel==='상품 상세'}">
<div class="crumb"><button @click="browse()">홈</button> / <template v-if="panel==='상품 상세'"><button @click="browse(categories[current.group].name,current.group)">{{categories[current.group].name}}</button> / <button @click="browse(categories[current.group].name,current.group,current.sub)">{{current.sub}}</button></template><template v-else>{{panel}}</template></div>
<h2 v-if="panel!=='매장 재고 찾기' && panel!=='상품 상세'">{{panel}}</h2>
      <SignupForm v-if="panel==='회원가입'" @home="browse()" />
      <div v-if="menu" class="mega">
        <section v-for="(c, i) in categories" :key="c.name">
          <button @click="browse(c.name, i)">{{ c.name }} <Icon name="next" /></button>
          <button v-for="child in c.subs" :key="child" @click="browse(c.name, i, child)">
            {{ child }}
          </button>
        </section>
      </div>
        <div class="brands" v-if="panel==='브랜드관'">
          <button class="row store" v-for="brand in brands" :key="brand" @click="brandShop(brand)"><span class="pack" :class="{pop:item.pop,soft:item.soft}" :style="item.photo" v-for="item in [products.find(p=>p.brand===brand)]" :key="item.id"></span>{{brand}}<Icon name="next"/></button>
        </div>
        <template v-if="panel==='최근 본 상품'">
          <p v-if="!recent.length" class="empty">아직 본 상품이 없어요.</p>
          <button class="row store inventory" v-for="p in recent.map(i=>products[i])" :key="p.id" @click="show('상품 상세',p)">
            <span class="pack" :class="{pop:p.pop,soft:p.soft}" :style="p.photo"></span><span>{{p.brand}} {{p.name}}</span><b>{{money(p.price)}}</b>
          </button>
        </template>
        <div v-if="panel==='뷰티 추천'" class="personal">
          <div><strong>연령대·지역 맞춤 추천</strong><p>연령대와 가까운 매장을 선택해 나에게 맞는 뷰티템을 찾아보세요.</p></div>
          <select aria-label="연령대" v-model="age" @change="lucky">
            <option value="">전체 연령대</option><option v-for="(_,a) in ageGroups" :key="a">{{a}}</option>
          </select>
          <select aria-label="지역" v-model="area" @change="lucky">
            <option value="">전체 지역</option><option v-for="(v,i) in stores" :value="String(i)" :key="v">{{v}}</option>
          </select>
        </div>
        <section class="draw"   v-if="panel === '뷰티 추천'">
          <div
            class="pack detail"
            :key="current.id"
            :class="{ pop: current.pop, soft: current.soft }"
            :style="current.photo"
          ></div>
          <div><b>{{age ? age+' 맞춤 뷰티템':'오늘의 뷰티템'}}{{area!==''?' · '+stores[area]+' 재고 '+current.stock[area]+'개':''}}</b>
          <h3>{{ current.brand }} {{ current.name }}</h3>
          <button class="primary" @click="show('상품 상세', current)">상품 보러가기</button>
          <button class="again" @click="lucky">다른 상품 추천받기</button></div>
        </section>
        <template v-if="panel === '상품 상세'">
          <div
            class="pack detail"
            :class="{ pop: current.pop, soft: current.soft }"
            :style="current.photo"
          ></div>
          <div class="info"><button class="brandLink" @click="brandShop(current.brand)">{{ current.brand }}<Icon name="next" /></button>
          <h3>{{ current.name }}</h3>
          <div class="price">
            <em>{{ current.sale }}%</em>{{ money(current.price) }} <del>{{ money(current.list) }}</del>
          </div>
          <button class="row branch" @click="show('매장 재고 찾기')">
            {{ stores[store] }} ·
            {{ current.stock[store] ? current.stock[store] + '개 남음' : '품절' }} <Icon name="next" />
          </button>
          <div class="row">
            <div class="step">
              <button aria-label="수량 감소" :disabled="qty <= 1" @click="qty--">−</button>{{ qty
              }}<button aria-label="수량 증가" :disabled="qty >= 20" @click="qty++">+</button>
            </div>
            <strong>{{ money(qty * current.price) }}</strong>
          </div>
          <div class="actions">
            <button
              :aria-pressed="likes.includes(current.id)"
              aria-label="찜하기"
              @click="like(current.id)"
            >
              <Icon name="heart" />
            </button>
            <button class="primary" @click="add(current, qty)">장바구니 담기</button>
          </div>
        </div></template>
        <template v-if="panel === '매장 재고 찾기'">
          <div class="stockFilters">
            <label>매장 선택<select v-model="store" aria-label="매장 선택">
              <option v-for="(v,i) in stores" :key="v" :value="i">{{v}}</option>
            </select></label>
            <label>카테고리<select aria-label="재고 카테고리" v-model="stockGroup"><option :value="-1">전체 카테고리</option><option v-for="(c,i) in categories" :key="c.name" :value="i">{{c.name}}</option></select></label>
          </div>
          <details ref="rankBox" class="rankBox">
            <summary>{{stores[store]}} 인기 상품 <strong>TOP 6</strong><Icon name="next"/></summary>
            <div class="rankRows">
              <button class="row store inventory" v-for="(p,i) in rankedItems" :key="p.id" @click="selectRank(p)">
                <b>{{i+1}}</b><span class="pack" :class="{pop:p.pop,soft:p.soft}" :style="p.photo"></span>
                <span>{{p.name}}</span><b>{{p.stock[store]?p.stock[store]+'개 남음':'품절'}}</b>
              </button>
            </div>
          </details>
          <div class="chips" id="stockControls">

            <button :class="{ selected: !byStore }" @click="byStore = false">상품별 재고</button
            ><button :class="{ selected: byStore }" @click="byStore = true">매장별 재고</button>
          </div>
          <label
            >상품 검색<input type="search" v-model="stockSearch" placeholder="상품명 또는 브랜드"
          /></label>
          <template v-if="byStore">
            <h3>{{stores[store]}} · {{categories[stockGroup]?.name || '전체'}} · {{stockItems.length}}개 상품</h3>
            <div ref="stockRows" class="stockRows" tabindex="0" aria-label="전체 상품 재고">
            <button
              class="row store inventory"
              v-for="p in stockItems"
              :key="p.id"
              @click="show('상품 상세', p)"
            >
              <span class="pack" :class="{ pop: p.pop, soft: p.soft }" :style="p.photo"></span>
              <span>{{ p.brand }} {{ p.name }}</span
              ><b>{{ p.stock[store] ? p.stock[store] + '개' : '품절' }}</b>
            </button>
            </div>
            <p v-if="!stockItems.length">검색한 상품이 없어요.</p>
          </template>
          <template v-else>
            <select
              v-model="current"
              aria-label="재고 조회 상품"
              v-if="stockItems.length"
              @change="stockSearch = ''"
            >
              <option v-for="p in stockItems" :value="p" :key="p.id">
                {{ p.brand }} · {{ p.name }}
              </option>
            </select>
            <p v-else>검색한 상품이 없어요.</p>
            <template v-if="stockItems.some((p) => p.id === current.id)">
              <label
                >매장 검색<input type="search" v-model="branch" placeholder="매장명으로 찾기"
              /></label>
              <button
                v-for="b in storeList"
                :key="b.i"
                class="row store"
                :class="{ chosen: store === b.i }"
                @click="store = b.i"
              >
                <span>{{ b.name }} {{ store === b.i ? '✓' : '' }}</span
                ><b>{{ current.stock[b.i] ? current.stock[b.i] + '개 남음' : '품절' }}</b>
              </button>
              <p v-if="!storeList.length">해당 매장이 없어요.</p>
              <button class="primary" @click="show('상품 상세', current)">상품 보기</button>
            </template>
          </template>
          <section class="storeMap">
            <h3>{{stores[store]}} · {{station[0]}} 주변</h3>
            <a :href="'https://www.google.com/maps/search/?api=1&query='+coordinates" target="_blank" rel="noopener">Google 지도에서 열기 ↗</a>
            <iframe class="mapHost" :key="store" :title="station[0]+' 주변 Google 지도'"
              :src="'https://www.google.com/maps?q='+coordinates+'&hl=ko&z=16&output=embed'"
              allowfullscreen referrerpolicy="no-referrer-when-downgrade"></iframe>

          </section>
        </template>
        <template v-if="panel === '장바구니' || panel === '주문서'">
          <div v-if="!count" class="empty">
            장바구니가 비어 있어요.<button class="primary" @click="browse()">쇼핑 계속하기</button>
          </div>
          <template v-else>
            <div v-for="p in basket" :key="p.id" class="line">
              <div class="pack mini" :class="{ pop: p.pop, soft: p.soft }" :style="p.photo"></div>
              <div>
                {{ p.brand }} {{ p.name }}<br /><b>{{ money(p.price * cart[p.id]) }}</b>
                <div v-if="panel === '장바구니'" class="step">
                  <button :disabled="cart[p.id] <= 1" @click="cart[p.id]--">−</button>{{ cart[p.id]
                  }}<button :disabled="cart[p.id] >= 20" @click="cart[p.id]++">+</button>
                </div>
                <span v-else> · {{ cart[p.id] }}개</span>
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
            <button v-if="panel === '장바구니'" class="primary" @click="show('주문서')">주문하기</button>
            <form v-else @submit.prevent="place">
              <label
                >받는 분<input v-model="recipient" required maxlength="30" placeholder="홍길동"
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
              <input aria-label="상세주소" ref="detailField" v-model="detail" maxlength="100" placeholder="상세주소 (동·호수 등, 선택)"/>
              <button type="button" class="manual" v-if="!manual" @click="manual=true;searching=false">주소 직접 입력</button>
              <button class="primary" :disabled="!validDelivery">
                모의 결제 · {{ money(total + shipping) }}
              </button>
            </form>
          </template>
        </template>
        <template v-if="panel === '주문 완료'">
          <h3>주문이 완료됐어요.</h3>
          <p>실제 결제 및 배송은 진행되지 않습니다.</p>
          <button class="primary" @click="show('주문 내역')">주문 내역 보기</button>
        </template>
        <template v-if="panel === '주문 내역'">
          <p v-if="!orders.length" class="empty">주문 내역이 없습니다.</p>
          <section v-for="(o, i) in orders" :key="i" class="order">
            <b class="row"
              >{{ o.date }}<span>{{ o.cancelled ? '취소 완료' : '주문 완료' }}</span></b
            >
            <p v-for="(n, id) in o.items" :key="id">{{ products[id].name }} × {{ n }}</p>
            <div class="row">
              {{ money(o.amount)
              }}<button v-if="!o.cancelled" @click="o.cancelled = true">주문 취소</button>
            </div>
          </section>
        </template>
        <p v-if="notice" role="status">{{ notice }}</p>
</section>
      <footer>엄니도영</footer>
    </div>
<div v-if="notice && !panel" role="status">{{notice}}</div>
  </div>
</template>
