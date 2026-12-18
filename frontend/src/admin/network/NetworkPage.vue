<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { format, getFacility } from '../shared/simulation'
import NetworkMap from './NetworkMap.vue'
import { central, places, placesIn, regionOf, regions, routes } from './routes'

const route = useRoute()
const router = useRouter()
const search = ref('')
const type = ref('')
const from = ref('')
const to = ref('')
const region = computed(() => regionOf(route.query.facility))
const selected = computed(() => places.find(p => p.id === route.query.facility) ?? central)
const local = computed(() => placesIn(region.value))
const visible = computed(() => local.value.filter(p => !type.value || p.type === type.value))
const matches = computed(() => places.filter(p => p.name.includes(search.value.trim())))
const endpoints = computed(() => region.value ? visible.value : places)
const trips = computed(() => routes.filter(t =>
  endpoints.value.includes(t.from) && endpoints.value.includes(t.to) &&
  (!from.value || t.from.id === from.value) && (!to.value || t.to.id === to.value)))
const alerts = computed(() => (region.value ? local.value : places).filter(p => p.status !== '정상'))

function resetRoutes() {
  from.value = ''
  to.value = ''
}

function select(id) {
  search.value = ''
  if (!visible.value.some(p => p.id === id)) type.value = ''
  router.push({ name:'network', query: id ? { facility:id } : {} })
}

function openRegion(r) {
  type.value = ''
  resetRoutes()
  select(r?.ids[0])
}

watch(region, () => {
  type.value = ''
  resetRoutes()
})
watch(selected, p => {
  if (type.value && type.value !== p.type) type.value = ''
})
watch(type, () => {
  resetRoutes()
  if (!visible.value.includes(selected.value) && visible.value.length) select(visible.value[0].id)
})
</script>

<template>
  <div class="row">
    <div class="row">
      <h1>전국 물류 네트워크</h1>
      <button v-if="region" class="back" @click="openRegion()">← 전국 보기</button>
    </div>
    <div class="row summary">
      <span>전체 거점 <b>{{ places.length }}</b></span>
      <span>운행 차량 <b>{{ routes.length }}</b></span>
      <span>배송 지연 <b>{{ places.reduce((n,p)=>n+(p.delayed ?? 0),0) }}건</b></span>
    </div>
  </div>
  <div class="network panel">
    <NetworkMap :region="region" :places="visible" :selected="selected" :trips="region ? trips : []"
      @region="openRegion" @select="select($event.id)"/>
    <aside>
      <div class="search">
        <input v-model="search" type="search" aria-label="전체 거점 검색" placeholder="거점명 검색"
          @keydown.esc="search=''" @keydown.enter="matches.length && select(matches[0].id)">
        <div v-if="search.trim()" class="results">
          <button v-for="p in matches" :key="p.id" class="entry" @click="select(p.id)">
            {{ p.name }} <small>{{ regionOf(p.id).name }}</small>
          </button>
          <p v-if="!matches.length">일치하는 거점이 없습니다.</p>
        </div>
      </div>
      <template v-if="!region">
        <h2>물류 권역</h2>
        <p class="hint">지도나 목록에서 권역을 선택해 확대하세요.</p>
        <button v-for="r in regions" :key="r.name" class="entry" @click="openRegion(r)">
          {{ r.name }} <small>{{ r.ids.length }}개 거점　›</small>
        </button>
      </template>
      <template v-else>
        <div class="row">
          <h2>{{ region.name }}</h2>
          <select v-model="type" aria-label="거점 유형">
            <option value="">전체 유형</option>
            <option v-for="value in new Set(local.map(p=>p.type))" :key="value">{{ value }}</option>
          </select>
        </div>
        <button v-for="p in visible" :key="p.id" class="entry" :class="{ chosen: selected===p }" @click="select(p.id)">
          {{ p.name }} <span class="status" :data-state="p.status">{{ p.status }}</span>
        </button>
      </template>
      <div class="detail">
        <div class="row">
          <small>{{ selected.type }}</small>
          <span class="status" :data-state="selected.status">{{ selected.status }}</span>
        </div>
        <h2>{{ selected.name }}</h2>
        <div class="row">
          <div v-for="[label,value] in [['보유 재고',selected.stock],['입고·도착',selected.inbound],['출고·판매',selected.outbound]]" :key="label">
            <small>{{ label }}</small><strong>{{ format(value) }}</strong>
          </div>
        </div>
        <RouterLink v-if="getFacility(selected.id)" :to="{name:'analytics',query:{facility:selected.id}}">거점 데이터 분석 →</RouterLink>
      </div>
    </aside>
  </div>
  <section class="panel">
    <div class="row pad">
      <h2>{{ region ? '권역 내' : '전국' }} 운송 경로 · {{ trips.length }}대</h2>
      <div class="row">
        <select v-model="from" aria-label="출발지">
          <option value="">전체 출발지</option>
          <option v-for="p in endpoints" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select> →
        <select v-model="to" aria-label="목적지">
          <option value="">전체 목적지</option>
          <option v-for="p in endpoints" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select>
      </div>
    </div>
    <div v-if="trips.length" class="scroll">
      <table>
        <thead><tr><th>차량</th><th>운송 유형</th><th>출발지</th><th>목적지</th></tr></thead>
        <tbody><tr v-for="trip in trips" :key="trip.vehicle">
          <td>{{ trip.vehicle }}</td><td>{{ trip.label }}</td><td>{{ trip.from.name }}</td><td>{{ trip.to.name }}</td>
        </tr></tbody>
      </table>
    </div>
    <p v-else class="pad">조건에 맞는 운송 경로가 없습니다.</p>
  </section>
  <section v-if="alerts.length" class="panel pad">
    <h2>운영 알림 · {{ alerts.length }}</h2>
    <button v-for="p in alerts" :key="p.id" class="entry" @click="select(p.id)">
      <span class="status" :data-state="p.status">{{ p.name }}</span>
      {{ p.delayed ? '배송 지연 '+p.delayed+'건' : '재고 부족 · 발주 필요' }} ›
    </button>
  </section>
</template>

<style scoped>
.network { display:grid; grid-template-columns:minmax(0,1fr) 316px; height:max(515px,calc(100dvh - 160px)) }
aside { border-left:1px solid var(--line); padding:16px; overflow:auto }
.summary { gap:24px; color:var(--muted); font-size:13px }
.summary b { margin-left:5px; color:#142b4a; font-size:17px }
.search { position:relative; margin-bottom:12px }
.search input { width:100%; padding:11px }
.results { position:absolute; background:white; z-index:3; width:100%; max-height:300px; overflow:auto; box-shadow:0 6px 20px #19365524; padding:8px }
.hint { margin:4px 0 12px }
.admin .entry { width:100%; display:flex; justify-content:space-between; padding:8px; border:0; border-bottom:1px solid var(--line); border-radius:0; font-weight:600 }
.entry small { font-weight:400 }
.admin .chosen { color:var(--blue); background:#eff6ff }
.detail { margin-top:12px; padding:12px; background:#f4f8fc; border-radius:10px }
.detail h2 { margin:4px 0 8px }
strong { display:block; font-size:17px }
.detail a { display:block; color:var(--blue); margin-top:14px; text-decoration:none; font-weight:600 }
.admin .back { color:var(--blue) }
@media(max-width:850px){
  .network { height:auto; grid-template-columns:minmax(0,1fr); grid-template-rows:max(440px,64dvh) auto }
  aside { border:0; padding:15px }
  .summary { gap:12px }
}
</style>
