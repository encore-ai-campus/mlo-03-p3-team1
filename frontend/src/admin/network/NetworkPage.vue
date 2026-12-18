<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { facilities, format, getFacility } from '../shared/simulation'
import MetricStrip from '../shared/MetricStrip.vue'
import NetworkMap from './NetworkMap.vue'
import { routes } from './routes'

const route = useRoute()
const router = useRouter()
const search = ref('')
const type = ref('')
const from = ref('')
const to = ref('')
const alerts = facilities.filter(item => item.status !== '정상')
const filtered = computed(() => facilities.filter(item =>
  (!type.value || item.type === type.value) && item.name.includes(search.value.trim())))
const selected = computed(() => filtered.value.find(item => item.id === route.query.facility) ?? filtered.value[0])
watch(filtered, places => {
  from.value = ''
  to.value = ''
  if ((search.value || type.value) && places.length && !places.some(p => p.id === route.query.facility)) {
    select(places[0])
  }
})
const trips = computed(() => routes.filter(trip =>
  (!from.value || trip.from.id === from.value) && (!to.value || trip.to.id === to.value) &&
  filtered.value.includes(trip.from) && filtered.value.includes(trip.to)))

function select(item) {
  if (!filtered.value.includes(item)) {
    type.value = ''
    search.value = ''
  }
  router.replace({ name:'network', query:{ facility:item.id } })
}
</script>

<template>
  <div class="row">
    <h1>전국 물류 네트워크</h1>
    <span class="hint">전국 기준 · 오늘의 운영 현황</span>
  </div>
  <MetricStrip :items="[
    ['물류 거점', facilities.length, '곳'], ['운행 중 차량', routes.length, '대'],
    ['배송 지연', facilities.reduce((sum,p)=>sum+p.delayed,0), '건'],
    ['재고 부족', facilities.filter(p=>p.status==='위험').length, '곳'],
  ]"/>
  <div class="split">
    <section class="panel">
      <div class="row pad">
        <input type="search" v-model="search" placeholder="거점명 검색" aria-label="거점명 검색">
        <select v-model="type" aria-label="시설 유형">
          <option value="">전체 유형</option>
          <option v-for="value in new Set(facilities.map(p=>p.type))" :key="value">{{ value }}</option>
        </select>
        <div class="row">
          <span v-for="state in ['정상','주의','위험']" :key="state" class="status" :data-state="state">{{ state }}</span>
        </div>
      </div>
      <NetworkMap v-if="selected" :places="filtered" :trips="trips" :selected="selected" @select="select"/>
      <p v-else class="pad">검색 조건에 맞는 거점이 없습니다.</p>
    </section>
    <aside class="panel">
      <div v-if="selected" class="pad">
        <div class="row">
          <small>{{ selected.id }} · {{ selected.type }}</small>
          <span class="status" :data-state="selected.status">{{ selected.status }}</span>
        </div>
        <select class="name" :value="selected.id" aria-label="거점 선택" @change="select(getFacility($event.target.value))">
          <option v-for="p in filtered" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select>
        <div class="row stats">
          <div v-for="[label,value] in [['보유 재고',selected.stock],['입고·도착',selected.inbound],['출고·판매',selected.outbound]]" :key="label">
            <small>{{ label }}</small><strong>{{ format(value) }}</strong>
          </div>
        </div>
        <RouterLink class="action" :to="{ name:'analytics', query:{ facility:selected.id } }">거점 데이터 분석 →</RouterLink>
      </div>
      <div class="pad alerts">
        <h2>운영 알림 · {{ alerts.length }}</h2>
        <button v-for="p in alerts" :key="p.id" class="row" @click="select(p)">
          <span class="status" :data-state="p.status">{{ p.name }}</span>
          {{ p.delayed ? '배송 지연 '+p.delayed+'건' : '재고 부족 · 발주 필요' }} ›
        </button>
      </div>
    </aside>
  </div>
  <section class="panel">
    <div class="row pad">
      <h2>운송 경로 · {{ trips.length }}대</h2>
      <div class="row">
        <select v-model="from" aria-label="출발지">
          <option value="">전체 출발지</option>
          <option v-for="p in filtered" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select> →
        <select v-model="to" aria-label="목적지">
          <option value="">전체 목적지</option>
          <option v-for="p in filtered" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select>
      </div>
    </div>
    <div class="scroll">
      <table v-if="trips.length">
        <thead><tr><th>차량</th><th>운송 유형</th><th>출발지</th><th>목적지</th></tr></thead>
        <tbody><tr v-for="trip in trips" :key="trip.vehicle">
          <td>{{ trip.vehicle }}</td><td>{{ trip.label }}</td><td>{{ trip.from.name }}</td><td>{{ trip.to.name }}</td>
        </tr></tbody>
      </table>
      <p v-else class="pad">조건에 맞는 운송 경로가 없습니다.</p>
    </div>
    <div class="pad hint">온라인 주문은 택배 허브와 지역 배송 터미널을 거쳐 고객에게 배송됩니다. 매장은 방문 고객에게 판매하고 부족한 재고를 센터에 발주합니다.</div>
  </section>
</template>

<style scoped>
.admin .name { font-size:21px; font-weight:700; border:none; padding:6px 0; width:100% }
.stats { margin:16px 0 22px }
strong { display:block; font-size:20px }
.alerts { border-top:1px solid var(--line) }
.alerts button { border:0; padding:13px 0; width:100%; font-size:13px }
.alerts h2 { margin-bottom:8px }
</style>
