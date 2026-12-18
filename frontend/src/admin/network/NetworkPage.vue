<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { format, getFacility } from '../shared/simulation'
import NetworkMap from './NetworkMap.vue'
import DriveView from './DriveView.vue'
import { findPlace, places, placesIn, regionOf, regions, routesIn } from './routes'
import './network.css'

const route = useRoute()
const router = useRouter()
const map = ref()
const search = ref('')
const type = ref('')
const from = ref('')
const to = ref('')
const speed = ref(matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 1)
const tab = ref('거점')
const focus = ref(null)
const mode = ref(regionOf(route.query.facility) ? '지도' : '주행')
const driving = ref(null)
const unavailable = ref(false)
function follow(trip) {
  driving.value = trip.vehicle
  mode.value = '주행'
}
const region = computed(() => regionOf(route.query.facility))
const selected = computed(() => findPlace(route.query.facility) ?? findPlace('DC-01'))
const local = computed(() => region.value ? placesIn(region.value) : places)
const visible = computed(() => local.value.filter(p => !type.value || p.type === type.value))
const matches = computed(() => places.filter(p => p.name.includes(search.value.trim()) ||
  p.id.includes(search.value.trim().toUpperCase())).slice(0,50))
const fleet = computed(() => routesIn(region.value))
const activeTrip = computed(() => fleet.value.find(t => t.vehicle === driving.value) ?? fleet.value[0])
const progress = ref(.31)
watch(activeTrip, () => { progress.value = .31 })
const origins = computed(() => [...new Set(fleet.value.map(t => t.from))])
const destinations = computed(() => [...new Set(fleet.value.filter(t => !from.value || t.from.id === from.value).map(t => t.to))])
const trips = computed(() => fleet.value.filter(t =>
  (!from.value || t.from.id === from.value) && (!to.value || t.to.id === to.value)))
const alerts = computed(() => local.value.filter(p => p.status && p.status !== '정상'))
const counts = computed(() => ['중앙 물류센터','지역 물류센터','오프라인 매장'].map(type =>
  local.value.filter(p => p.type === type).length))
const list = ref()
function clearFocus() {
  focus.value = null
  from.value = to.value = ''
  nextTick(() => map.value?.fit())
}
function select(id) {
  search.value = ''
  if (type.value !== findPlace(id)?.type) type.value = ''
  tab.value = '거점'
  if (focus.value || from.value || to.value || !id || id === region.value?.hub) clearFocus()
  router.push({name:'network',query:id ? { facility:id } : {}})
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
  type.value = ''
  tab.value = value
}
watch(region, () => {
  mode.value = '지도'
  type.value = from.value = to.value = ''
  focus.value = null
  tab.value = '거점'
})
watch(type, () => {
  if (type.value && !visible.value.includes(selected.value)) select(visible.value[0]?.id)
})
watch([tab,region,type], () => { if (list.value) list.value.scrollTop = 0 })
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
    <NetworkMap ref="map" :region="region" :places="visible" :selected="selected"
      :trips="trips" :speed="speed" :focus="focus" @region="select($event.hub)"
      @select="select" @track="track"/>
    <aside class="console">
      <div class="heading">
        <button v-if="region" class="return" @click="select()">← 전국 보기</button>
        <h1>{{ region?.name ?? '전국' }} 물류 네트워크 <small>시뮬레이션</small></h1>
        <div class="stats">
          <div v-for="(label,i) in ['중앙센터','지역센터','매장']" :key="label">
            <span>{{label}}</span><strong>{{format(counts[i])}}</strong>
          </div>
        </div>
        <div class="lookup">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <circle cx="10" cy="10" r="7"/><path d="m15 15 7 7"/>
          </svg>
          <input type="search" v-model="search" placeholder="거점명 또는 ID 검색" aria-label="전체 거점 검색"
            @keydown.esc="search=''" @keydown.enter="matches.length && select(matches[0].id)">
          <div class="results" v-if="search.trim()">
            <button v-for="p in matches" :key="p.id" @click="select(p.id)">{{p.name}} <small>{{regionOf(p.id).name}}</small></button>
            <p v-if="!matches.length">검색 결과가 없습니다.</p>
          </div>
        </div>
      </div>
      <div class="tabs">
        <button v-for="name in ['거점','운송','알림']" :key="name" :aria-pressed="tab===name" @click="changeTab(name)">
          {{name==='거점' && !region ? '권역' : name}}
          <small v-if="name==='알림'">{{alerts.length}}</small>
        </button>
      </div>
      <div class="entries" ref="list">
        <template v-if="tab==='거점'">
          <template v-if="!region">
            <button class="area" v-for="r in regions" :key="r.hub" @click="select(r.hub)">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
                <path d="M3 21V8L12 3 21 8V21H3ZM7 21V11H17V21M7 14H17M7 17H17"/>
              </svg>
              <b>{{r.name}}</b><small>{{findPlace(r.hub).name}}</small><i>›</i>
            </button>
          </template>
          <template v-else>
            <div class="facility">
              <small>{{selected.type}} · {{selected.id}}</small>
              <h2>{{selected.name}}</h2>
              <template v-if="getFacility(selected.id)">
                <p>재고 {{format(selected.stock)}}　입고 {{format(selected.inbound)}}　출고 {{format(selected.outbound)}}</p>
                <RouterLink :to="{name:'analytics',query:{facility:selected.id}}">거점 데이터 분석 →</RouterLink>
              </template>
            </div>
            <select v-model="type" aria-label="거점 유형">
              <option value="">전체 유형</option>
              <option v-for="value in new Set(local.map(p=>p.type))" :key="value">{{value}}</option>
            </select>
            <button v-for="p in visible" :key="p.id" :aria-pressed="p.id===selected.id" @click="select(p.id)">
              {{p.name}}<small>{{p.status ?? p.id}}</small>
            </button>
          </template>
        </template>
        <template v-if="tab==='운송'">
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
            <small>{{t.vehicle}} · {{t.label}}</small>{{t.from.name}} → {{t.to.name}}
          </button>
          <p v-if="!trips.length">조건에 맞는 운송 경로가 없습니다.</p>
        </template>
        <template v-if="tab==='알림'">
          <button v-for="p in alerts" :key="p.id" @click="select(p.id)">
            {{p.name}}<small>{{p.delayed ? '배송 지연 '+p.delayed+'건' : '재고 부족'}}</small>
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
      <span class="line">간선 운송</span>
      <span v-if="region || focus" class="line delivery">매장 배송</span>
      <span v-if="region" class="square">지역 거점</span>
      <span v-if="region" class="dot">매장</span>
    </div>
    <div class="credits">
      <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a>
      · <a href="https://github.com/tilezen/joerd/blob/master/docs/attribution.md" target="_blank" rel="noopener">Mapzen Terrain</a>
    </div>
    </template>
  </section>
</template>
