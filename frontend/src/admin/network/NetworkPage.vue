<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { format, getFacility } from '../shared/simulation'
import NetworkMap from './NetworkMap.vue'
import DriveView from './DriveView.vue'
import { direction, filterPlaces, places, regionOf, regions } from './routes'
import { areaOf, filterByProduct, networkData, palette, request } from './warehouse'
import StockList from './StockList.vue'
import InventoryFilter from './InventoryFilter.vue'
import './network.css'

const route = useRoute()
const router = useRouter()
const map = ref()
const search = ref('')
const type = ref('')
const status = ref('')
const types = [...new Set(places.map(p => p.type))]
const statuses = Object.keys(palette)
const network = shallowRef(networkData())
const findPlace = id => network.value.index.get(id)
const token = ref('')
const keyInput = ref('')
const product = shallowRef(null)
const loading = ref(false)
const connected = ref(false)
const error = ref('')
let controller
async function loadNetwork(key = '') {
  controller?.abort()
  controller = new AbortController()
  const { signal } = controller
  loading.value = true
  error.value = ''
  keyInput.value = ''
  try {
    const rows = await request(key ? '/inventory' : '/locations', key, signal)
    if (signal.aborted) return
    network.value = networkData(rows)
    connected.value = true
    token.value = key
    focus.value = null
    from.value = to.value = ''
    product.value = null
  } catch (e) {
    if (!signal.aborted) error.value = key ? e.message : '거점 API 연결 실패 · 기존 모의 지도 표시 중'
  } finally {
    if (!signal.aborted) loading.value = false
  }
}
function lock() {
  token.value = ''
  product.value = null
  network.value = networkData()
  connected.value = false
  focus.value = null
  loadNetwork()
}
onMounted(() => loadNetwork())
onUnmounted(() => controller?.abort())
const from = ref('')
const to = ref('')
const speed = ref(matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 1)
const tab = ref('거점')
const focus = ref(null)
const mode = ref((route.query.facility || route.query.area) ? '지도' : '주행')
const driving = ref(null)
const unavailable = ref(false)
function follow(trip) {
  driving.value = trip.vehicle
  mode.value = '주행'
}
const region = computed(() => areaOf(findPlace(route.query.facility)) ?? regionOf(route.query.facility)
  ?? regions.find(r => r.hub === route.query.area))
const local = computed(() => network.value.all.filter(p => !region.value || areaOf(p) === region.value))
const filtered = computed(() => Boolean(product.value || type.value || status.value || search.value.trim()))
const visible = computed(() => {
  const rows = filterPlaces(local.value, type.value, status.value, search.value)
  return filterByProduct(rows, product.value?.quantities)
})
const counts = computed(() => types.map(type => ({
  type, count: local.value.filter(p => p.type === type).length,
})))
const selected = computed(() => visible.value.find(p => p.id === route.query.facility))
const expectedDate = computed(() => {
  if (selected.value?.days == null) return selected.value?.expected === 0 ? '없음' : '—'
  const date = new Date()
  date.setDate(date.getDate() + selected.value.days)
  return date.toLocaleDateString('ko-KR', { month:'long', day:'numeric' })
})
const fleet = computed(() => network.value.fleet.filter(t => !region.value ||
  (areaOf(t.from) === region.value && areaOf(t.to) === region.value)))
const activeTrip = computed(() => fleet.value.find(t => t.vehicle === driving.value) ?? fleet.value[0])
const progress = ref(.31)
watch(activeTrip, () => { progress.value = .31 })
const origins = computed(() => [...new Set(fleet.value.map(t => t.from))])
const destinations = computed(() => [...new Set(fleet.value.filter(t => !from.value || t.from.id === from.value).map(t => t.to))])
const trips = computed(() => fleet.value.filter(t =>
  (!from.value || t.from.id === from.value) && (!to.value || t.to.id === to.value)))
const alerts = computed(() => visible.value.filter(p => !['정상','미집계'].includes(p.status)))
const list = ref()
function clearFocus() {
  focus.value = null
  from.value = to.value = ''
  nextTick(() => map.value?.fit())
}
function select(id) {
  const place = findPlace(id)
  if (product.value && !product.value.quantities.has(id)) product.value = null
  if (type.value && place?.type !== type.value) type.value = ''
  if (status.value && place?.status !== status.value) status.value = ''
  search.value = ''
  mode.value = '지도'
  if (list.value) list.value.scrollTop = 0
  tab.value = '거점'
  if (focus.value || from.value || to.value || !id || id === region.value?.hub) clearFocus()
  router.push({name:'network',query:id ? { facility:id } : {}})
}
function changeArea(area) {
  clearFocus()
  router.push({name:'network',query:area ? {area} : {}})
}
function resetFilters() {
  product.value = null
  tab.value = '거점'
  type.value = status.value = search.value = ''
  changeArea()
}
function track(t) {
  driving.value = t.vehicle
  tab.value = '운송'
  focus.value = t
  from.value = t.from.id
  to.value = t.to.id
}
function changeTab(value) {
  if (tab.value === '운송') clearFocus()
  tab.value = value
}
watch(region, () => {
  mode.value = '지도'
  from.value = to.value = ''
  focus.value = null
  tab.value = '거점'
})
watch(product, () => {
  if (product.value) {
    tab.value = '거점'
    clearFocus()
  }
})
watch([tab,region,type,status,search,product], () => { if (list.value) list.value.scrollTop = 0 })
</script>

<template>
  <section class="command" :class="{driving:mode!=='지도'}">
    <div class="modes" aria-label="화면 선택">
      <button v-for="name in ['주행','분할','지도','조용히']" :key="name" :aria-pressed="mode===name"
        :disabled="unavailable && name!=='지도'" @click="mode=name">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
          <path v-if="name==='주행'" d="M3 21 8 3M21 21 16 3M12 4V9M12 14V20"/>
          <path v-else-if="name==='분할'" d="M2 4H22V20H2ZM14 4V20"/>
          <path v-else-if="name==='지도'" d="M2 6 9 3 15 6 22 3V18L15 21 9 18 2 21ZM9 3V18M15 6V21"/>
          <path v-else d="M21 14A9 9 0 0 1 10 3 9 9 0 1 0 21 14Z"/>
        </svg>
        {{name}}
      </button>
    </div>
    <DriveView v-if="mode!=='지도'" :mode="mode" :trip="activeTrip" :fleet="fleet"
      v-model:speed="speed" v-model:progress="progress" @vehicle="driving=$event" @map="mode='지도'"
      @unavailable="unavailable=true; mode='지도'"/>
    <template v-else>
    <span v-if="unavailable" class="fallback" role="status">3D 주행을 사용할 수 없어 지도로 표시합니다.</span>
    <NetworkMap ref="map" :region="region" :places="visible" :selected="selected" :filtered="filtered" :quantities="product?.quantities"
      :trips="trips" :speed="speed" :focus="focus" @region="changeArea($event.hub)"
      @select="select" @track="track"/>
    <aside class="console">
      <div class="heading">
        <button v-if="region" class="return" @click="changeArea()">← 전국 보기</button>
        <h1>{{ region?.name ?? '전국' }} 물류 네트워크 <small>시뮬레이션</small></h1>
        <div class="lookup">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <circle cx="10" cy="10" r="7"/><path d="m15 15 7 7"/>
          </svg>
          <input type="search" v-model="search" placeholder="거점명 또는 ID 검색" aria-label="거점 검색"
            @keydown.esc="search=''" @keydown.enter="visible.length && select(visible[0].id)">
        </div>
        <form v-if="!token" class="access" @submit.prevent="loadNetwork(keyInput)">
          <input type="password" v-model="keyInput" aria-label="관리자 조회 키" placeholder="관리자 재고 조회 키" autocomplete="off" required>
          <button :disabled="loading">재고 열기</button>
        </form>
        <template v-else>
          <InventoryFilter :token="token" v-model="product"/>
          <button class="lock" @click="lock">재고 잠금</button>
        </template>
        <p v-if="loading" role="status">거점 불러오는 중…</p>
        <p v-if="error" role="alert">{{error}} <button v-if="!connected" @click="loadNetwork()">재시도</button></p>
        <div class="site-filters">
          <select :value="region?.hub ?? ''" aria-label="지역" @change="changeArea($event.target.value)">
            <option value="">전국</option>
            <option v-for="r in regions" :key="r.hub" :value="r.hub">{{r.name}}</option>
          </select>
          <select v-model="type" aria-label="거점 유형">
            <option value="">전체 유형</option>
            <option v-for="item in counts" :key="item.type" :value="item.type">{{item.type}} ({{item.count}})</option>
          </select>
          <select v-model="status" aria-label="운영 상태">
            <option value="">전체 상태</option>
            <option v-for="value in statuses" :key="value">{{value}}</option>
          </select>
          <button @click="resetFilters">필터 초기화</button>
        </div>
      </div>
      <div class="tabs">
        <button v-for="name in ['거점','운송','알림']" :key="name" :aria-pressed="tab===name" @click="changeTab(name)">
          {{name==='거점' && !region && !filtered ? '권역' : name}}
          <small v-if="name==='거점'">{{format(visible.length)}}</small>
          <small v-if="name==='알림'">{{alerts.length}}</small>
        </button>
      </div>
      <div class="entries" ref="list">
        <template v-if="tab==='거점'">
          <template v-if="!region && !filtered">
            <button class="area" v-for="r in regions" :key="r.hub" @click="select(r.hub)">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
                <path d="M3 21V8L12 3 21 8V21H3ZM7 21V11H17V21M7 14H17M7 17H17"/>
              </svg>
              <b>{{r.name}}</b><small>{{findPlace(r.hub).name}}</small><i>›</i>
            </button>
          </template>
          <template v-else>
            <p v-if="connected && route.query.facility && !findPlace(route.query.facility)">
              이전 모의 매장입니다. 권역에서 실제 매장을 선택하세요.
            </p>
            <article v-if="selected" class="facility" aria-live="polite">
              <div class="meta">{{selected.type}} · {{selected.id}}<b :data-status="selected.status">{{selected.status}}</b></div>
              <h2>{{selected.name}}</h2>
              <p v-if="selected.address">{{selected.address}} · 상가정보 2026.09</p>
              <p v-if="connected && !token">관리자 조회 키를 입력하면 상품별 재고가 표시됩니다.</p>
              <StockList v-if="token" :site="selected.id" :token="token" :product="product"/>
              <div class="load">적재율 <strong>{{selected.utilization == null ? '—' : selected.utilization.toFixed(1)+'%'}}</strong></div>
              <progress v-if="selected.utilization != null" max="100" :value="selected.utilization" aria-label="적재율"/>
              <dl>
                <div v-for="[key,label] in [['stock','현재 재고'],['capacity','최대 수용량'],['inbound','금일 입고량'],['outbound','금일 출고량'],['expected','입고 예정 수량'],['pending','출고 대기']]" :key="key">
                  <dt>{{label}}</dt><dd>{{format(selected[key])}}{{selected[key]!=null?'개':''}}</dd>
                </div>
              </dl>
              <div class="load">입고 예정일 <b>{{expectedDate}}</b></div>
              <p>{{selected.status==='미집계'?'실적 미집계':selected.stock===null?'통과 거점 · 재고 미보관 · 모의 일정':'시뮬레이션 · 수량 단위 개'}}</p>
              <RouterLink v-if="getFacility(selected.id)" :to="{name:'analytics',query:{facility:selected.id}}">거점 데이터 분석 →</RouterLink>
            </article>
            <p v-if="!visible.length" role="status">조건에 맞는 거점이 없습니다.</p>
            <button v-for="p in visible" :key="p.id" :aria-pressed="p.id===selected?.id" @click="select(p.id)">
              {{p.name}}<strong v-if="product">{{format(product.quantities.get(p.id))}}개</strong><small :data-status="p.status">{{p.status}}</small>
            </button>
          </template>
        </template>
        <template v-if="tab==='운송'">
          <p>선택 거점 기준 입·출고 표시<br>그 외 간선은 도착지 입고, 매장 배송은 출발지 출고</p>
          <div class="filters">
            <select v-model="from" aria-label="출발지" @change="to=''; focus=null; map.fit()">
              <option value="">전체 출발지</option>
              <option v-for="p in origins" :key="p.id" :value="p.id">{{p.name}}</option>
            </select>
            <select v-model="to" aria-label="목적지" @change="focus=null; map.fit()">
              <option value="">전체 목적지</option>
              <option v-for="p in destinations" :key="p.id" :value="p.id">{{p.name}}</option>
            </select>
          </div>
          <button v-if="from||to" class="return" @click="clearFocus">← 전체 운송 경로</button>
          <button v-if="focus && !unavailable" class="follow" @click="follow(focus)">{{focus.vehicle}} 주행 보기 →</button>
          <button class="trip" v-for="t in trips" :key="t.vehicle" @click="track(t)">
            <small>{{direction(t,selected)}} · {{t.vehicle}} · {{t.label}}</small>{{t.from.name}} → {{t.to.name}}
          </button>
          <p v-if="!trips.length">조건에 맞는 운송 경로가 없습니다.</p>
        </template>
        <template v-if="tab==='알림'">
          <button v-for="p in alerts" :key="p.id" @click="select(p.id)">
            {{p.name}}<small>{{p.status}}{{p.delayed ? ' · 지연 '+p.delayed+'건' : ''}}</small>
          </button>
          <p v-if="!alerts.length">현재 운영 알림이 없습니다.</p>
        </template>
      </div>
    </aside>
    <div class="playback">
      <button :aria-label="speed?'일시 정지':'재생'" @click="speed=speed?0:1">
        <svg viewBox="0 0 20 20" width="16" height="16" fill="currentColor">
          <path :d="speed?'M4 3H8V17H4ZM12 3H16V17H12Z':'M4 2L18 10L4 18Z'"/>
        </svg>
      </button>
      <span>{{speed?'운행 중':'일시 정지'}} <b>{{trips.length}}대</b></span>
      <button v-for="v in [1,2,4]" :key="v" :aria-pressed="speed===v" @click="speed=v">{{v}}×</button>
    </div>
    <div class="key">
      <span class="line">입고 · 청록</span>
      <span class="line delivery">출고 · 주황</span>
      <span v-for="(color,name) in palette" :key="name" class="condition" :style="{'--state':color}">{{name}}</span>
    </div>
    <div class="credits">
      <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a>
      · <a href="https://github.com/tilezen/joerd/blob/master/docs/attribution.md" target="_blank" rel="noopener">Mapzen Terrain</a>
    </div>
    </template>
  </section>
</template>
