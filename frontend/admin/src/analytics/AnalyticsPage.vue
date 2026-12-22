<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { facilities, getFacility, format } from '../shared/simulation'
import MetricStrip from '../shared/MetricStrip.vue'
import { summarize } from './metrics'

const route = useRoute()
const router = useRouter()
const place = computed(() => getFacility(route.query.facility))
const rows = computed(() => place.value ? [place.value] : facilities)
const stats = computed(() => summarize(rows.value))
const series = computed(() => [...stats.value.demand, stats.value.forecast])
const issues = computed(() => rows.value.filter(item => item.status !== '정상'))
const comparison = facilities.map(item => ({ ...item, ...summarize([item]) }))

function change(id) {
  router.replace({ name:'analytics', query: id ? { facility:id } : {} })
}
</script>

<template>
  <div class="row">
    <h1>데이터 분석</h1>
    <select aria-label="분석 거점" :value="place?.id ?? ''" @change="change($event.target.value)">
      <option value="">전국 전체</option>
      <option v-for="item in facilities" :key="item.id" :value="item.id">{{ item.name }}</option>
    </select>
  </div>
  <MetricStrip :items="[
    ['오늘 처리 생산성',stats.productivity,'개/인시'],
    ['배송 지연율',stats.delayRate,'%'],
    ['재고 보충률',stats.fillRate,'%'],
    ['내일 예상 수요',stats.forecast,'개'],
  ]"/>
  <div class="split">
    <section class="panel pad">
      <div class="row"><h2>최근 7일 수요</h2><small>내일 예측 · 최근 3일 평균</small></div>
      <div class="scroll">
        <div class="chart">
          <div v-for="(value,i) in series" :key="i" class="column">
            {{ format(value) }}
            <div class="bar-value" :style="{height: value / Math.max(1,...series) * 75 + '%'}"></div>
            <small>{{ ['6일 전','5일 전','4일 전','3일 전','2일 전','어제','오늘','내일'][i] }}</small>
          </div>
        </div>
      </div>
    </section>
    <section class="panel pad">
      <h2>이상 징후 · {{ issues.length }}</h2>
      <p v-if="!issues.length" class="hint">배송 지연과 재고 부족이 없습니다.</p>
      <RouterLink v-for="item in issues" :key="item.id" class="issue"
        :to="{name:'network',query:{facility:item.id}}">
        <span class="status" :data-state="item.status">{{ item.name }} ↗</span>
        <small v-if="item.delayed">배송 {{ item.deliveries }}건 중 {{ item.delayed }}건 지연</small>
        <small v-if="item.status==='위험'">오늘 수요 대비 재고 {{ item.demand.at(-1)-item.stock }}개 부족</small>
      </RouterLink>
    </section>
  </div>
  <section class="panel">
    <div class="row pad"><h2>전국 거점별 비교</h2><small>거점명을 선택하면 지도로 이동합니다.</small></div>
    <div class="scroll">
      <table>
        <thead><tr><th>거점</th><th>출고·판매량</th><th>생산성 (개/인시)</th><th>배송 지연율 (%)</th><th>재고 보충률 (%)</th><th>내일 수요 (개)</th></tr></thead>
        <tbody>
          <tr v-for="item in comparison" :key="item.id" :class="{active:item.id===place?.id}">
            <td><RouterLink :to="{name:'network',query:{facility:item.id}}">{{ item.name }} ↗</RouterLink></td>
            <td>{{ format(item.outbound) }}</td><td>{{ format(item.productivity) }}</td>
            <td>{{ format(item.delayRate) }}</td><td>{{ format(item.fillRate) }}</td><td>{{ format(item.forecast) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="pad hint">생산성은 작업 1인당 시간당 처리량이며, 재고 보충률은 요청 수량 중 보충된 비율입니다. 집계 대상이 없으면 — 로 표시합니다.</div>
  </section>
</template>

<style scoped>
.chart { min-width:460px; height:235px; display:flex; background:repeating-linear-gradient(to top,transparent 0 48px,#edf1f7 49px 50px); margin-top:12px }
.column { flex:1; display:flex; flex-direction:column; justify-content:flex-end; align-items:center; gap:6px; font-size:12px; font-weight:600 }
.bar-value { width:49%; background:#4276eb; border-radius:6px 6px 0 0 }
.column:last-child .bar-value { background:repeating-linear-gradient(135deg,#119a86 0 5px,#37b39e 5px 9px) }
.issue { display:grid; gap:4px; padding:15px 0; text-decoration:none; border-bottom:1px solid var(--line) }
.active, .issue:hover { background:#eff6ff }
</style>
