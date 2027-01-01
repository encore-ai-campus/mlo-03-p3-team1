<script setup>
import { computed, ref, watch } from 'vue'
import { format } from '../shared/simulation'
import { koreaDate, matchesProduct } from './movements'
import { replenishment } from './replenishment'

const props = defineProps(['site','items','totals','history','now','product'])
const plan = computed(() => replenishment(props.site,props.items,props.history,props.now))
const search = ref(props.product ? String(props.product.id) : '')
const action = ref('')
const page = ref(1)
const size = 8
const risk = computed(() => plan.value.filter(row => row.short || row.reorder))
const capacityGap = computed(() => {
  const {stock,capacity} = props.site
  if (stock == null || !capacity) return null
  return Math.max(0,Math.ceil(capacity/5)-stock)
})
const total = key => plan.value.reduce((sum,row) => sum+row[key],0)
const results = computed(() => plan.value.filter(row =>
  (!action.value || row.action === action.value) && matchesProduct(row,search.value)))
const visible = computed(() => results.value.slice((page.value-1)*size,page.value*size))
watch([action,search,plan], () => { page.value = 1 })
watch(visible, rows => props.totals.load(rows.map(row => row.id)), { immediate:true })
function elsewhere(row) {
  const all = props.totals.of(row.id)
  return all == null ? '—' : format(Math.max(0,all-row.quantity))
}
</script>

<template>
  <p v-if="!items.length" role="status">보유 상품이 없어 부족량을 계산할 수 없습니다. 미보유 상품의 주문을 별도로 확인하세요.</p>
  <section v-else class="overview" aria-label="모의 보충 계획">
    <p v-if="capacityGap && site.status==='재고 부족'" class="reason">
      거점 적재율이 20% 미만입니다. 기준까지 {{format(capacityGap)}}개가 부족합니다.
      상품별 발주량은 출고 수요와 입고 일정에 따라 달라집니다.
    </p>
    <div class="summary" :class="{urgent:total('urgent')}">
      <div>
        <small>거점 전체 · 보유 {{format(items.length)}}종 중 {{format(risk.length)}}종 확인 필요</small>
        <h3 v-if="total('urgent')">내일 출고 전 {{format(total('urgent'))}}개 긴급 확보 필요</h3>
        <h3 v-else-if="total('short')">내일 출고 전 입고 시각을 확인하세요</h3>
        <h3 v-else-if="total('reorder')">출고 후 안전재고 보충이 필요합니다</h3>
        <h3 v-else>내일 출고 후에도 안전재고를 충족합니다</h3>
        <span v-if="site.expected == null">입고 계획 미집계 · 발주 전 미등록 입고를 확인하세요.</span>
        <span v-else-if="total('urgent')">타 거점 이동 또는 긴급 발주를 검토하세요.</span>
        <span v-else-if="site.expected">입고 예정분은 출고 전에 도착하는지 확인하세요.</span>
        <span v-else>예정된 입고가 없습니다.</span>
      </div>
      <div><small>내일 {{site.pending == null ? '출고 추정' : '모의 주문'}}</small><b>{{format(total('outbound'))}}개</b></div>
      <div><small>입고 전 부족</small><b>{{format(total('short'))}}개</b></div>
      <div><small>발주 검토 · 긴급 포함</small><b>{{format(total('reorder'))}}개</b></div>
    </div>
    <details>
      <summary>모의 계산 기준 · 실제 주문 및 발주와 연동되지 않습니다</summary>
      보유 상품만 대상으로 어제까지 7일간 모의 출고 비중에 따라 거점 입고·출고 대기를 배분합니다.
      출고 이력이 전혀 없으면 균등 배분합니다. 출고 대기는 내일({{koreaDate(now,-1)}}) 주문으로 가정하며,
      미집계 시 일평균 출고량을 올림합니다. 출고 후 잔량은 입고 전 기준입니다.
      긴급 확보량은 내일까지의 입고를 반영한 부족분입니다. 발주 검토량은 3일 내 입고를 반영해
      이틀치 평균 수요를 확보하는 데 필요한 수량이며 긴급 확보량 이상입니다. 일정 미집계분은 제외합니다. 타 거점 재고는 전체에서 현재 거점 수량을 뺀 값으로 이동 가능 여부는 별도 확인이 필요합니다.
    </details>
    <div class="tools">
      <strong>상품별 우선순위 · {{format(results.length)}}종</strong>
      <select v-model="action" aria-label="조치 필터">
        <option value="">전체 조치</option>
        <option v-for="name in ['긴급 확보','입고 확인','발주 검토','여유']" :key="name">{{name}}</option>
      </select>
      <input v-model="search" type="search" placeholder="상품명 · 브랜드 · 상품 ID" aria-label="우선순위 상품 검색">
    </div>
    <p v-if="!results.length" role="status">조건에 맞는 상품이 없습니다.</p>
    <div v-else class="scroll">
      <table aria-label="상품별 모의 보충 우선순위">
        <thead><tr><th>조치</th><th>상품명</th><th>현재고</th><th>내일 출고</th><th>출고 후</th>
          <th>입고 예정</th><th>안전재고</th><th>긴급 확보</th><th>발주 검토</th><th>타 거점 재고</th></tr></thead>
        <tbody><tr v-for="row in visible" :key="row.id">
          <td><strong :class="{danger:row.urgent,warning:!row.urgent && (row.short || row.reorder)}">{{row.action}}</strong></td>
          <td>{{row.name}}<small>#{{row.id}} · {{row.brand}}</small></td>
          <td>{{format(row.quantity)}}</td><td>{{format(row.outbound)}}</td>
          <td :class="{danger:row.short}">{{format(row.remaining)}}</td>
          <td>{{row.incoming == null ? '미집계' : row.incoming ? '+'+format(row.incoming) : '없음'}}
            <small v-if="row.incoming">{{site.days == null ? '일정 미정' : koreaDate(now,-site.days)}}</small>
          </td>
          <td>{{format(row.safety)}}</td><td :class="{danger:row.urgent}">{{format(row.urgent)}}</td><td><b>{{format(row.reorder)}}</b></td>
          <td>{{elsewhere(row)}}</td>
        </tr></tbody>
      </table>
    </div>
    <div v-if="results.length>size" class="pages">
      <button :disabled="page===1" @click="page--">이전</button>{{page}} / {{Math.ceil(results.length/size)}}
      <button :disabled="page*size>=results.length" @click="page++">다음</button>
    </div>
  </section>
</template>

<style scoped>
.reason {color:#8a4512;margin:0 0 12px;line-height:1.5}
.overview {font-variant-numeric:tabular-nums;font-size:14px}
.summary,.tools,.pages {display:flex;align-items:center;gap:16px;flex-wrap:wrap}
.summary {background:#f1f8ee;border-radius:14px;padding:18px 22px;gap:24px}
.summary.urgent {background:#fff3ed}
.summary div:first-child,.tools strong {margin-right:auto}
.summary b {display:block;font-size:22px;margin-top:5px}
.summary h3 {font-size:20px;margin:5px 0}
.danger,.urgent h3 {color:#ad2738;font-weight:750}
.warning {color:#935000}
small,details {color:#526553;font-size:13px}
details {margin:12px 0 18px;line-height:1.7}
summary {cursor:pointer}
.tools {margin:12px 0;gap:8px}
.tools strong {font-size:16px}
.scroll {overflow:auto}
.overview th,.overview td {padding:12px}
th {background:#f4f7f2}
tr:hover {background:#f9fcf6}
:is(th,td):nth-child(-n+2) {text-align:left}
td:nth-child(2) {min-width:190px;white-space:normal;overflow-wrap:anywhere}
td small {display:block;margin-top:4px}
.pages {justify-content:center;margin:14px 0}
@media(max-width:760px){
  .summary {padding:14px;gap:12px}
  .summary div:first-child,.tools strong {width:100%}
  .summary b,.summary h3 {font-size:16px}
  .summary small {font-size:11px}
  input {flex:1;min-width:125px}
  .overview th,.overview td {padding:9px 6px}
  td:nth-child(2) {min-width:122px}
}
</style>
