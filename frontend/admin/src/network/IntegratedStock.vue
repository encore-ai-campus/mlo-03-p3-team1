<script setup>
import { computed, ref, watch } from 'vue'
import { format } from '../shared/simulation'
import { integratedStock } from './warehouse'

const { site } = defineProps(['site'])
const filter = ref('all')
const input = ref('')
const search = ref('')
const page = ref(0)
const result = ref(null)
const failure = ref('')
const pending = ref(true)
const selected = ref(null)
const detail = ref(null)
const detailError = ref('')
const size = 10
const statuses = { out: '품절', low: '부족', normal: '정상' }
const pageCount = computed(() => Math.max(1, Math.ceil((result.value?.total ?? 0) / size)))
const date = new Intl.DateTimeFormat('ko-KR', { dateStyle: 'short', timeStyle: 'short', timeZone: 'Asia/Seoul' })

watch([filter, search], () => { page.value = 0; selected.value = null })
watch([() => site.id, filter, search, page], ([id, status, q, offset], _, cleanup) => {
  const controller = new AbortController()
  result.value = null
  pending.value = true
  let active = false
  async function load() {
    if (active) return
    active = true
    try {
      const next = await integratedStock(`warehouses/${encodeURIComponent(id)}`,
        { status, q, limit: size, offset: offset * size }, controller.signal)
      if (!controller.signal.aborted) {
        if (offset && next.total <= offset * size) page.value = Math.max(0, Math.ceil(next.total / size) - 1)
        result.value = next
        failure.value = ''
      }
    } catch (error) {
      if (!controller.signal.aborted) failure.value = error.message
    } finally {
      active = false
      if (!controller.signal.aborted) pending.value = false
    }
  }
  load()
  const timer = setInterval(load, 15000)
  cleanup(() => { clearInterval(timer); controller.abort() })
}, { immediate: true })

watch(selected, async (product, _, cleanup) => {
  detail.value = null
  detailError.value = ''
  if (!product) return
  const controller = new AbortController()
  cleanup(() => controller.abort())
  try {
    const data = await integratedStock(`products/${product.product_id}`, { warehouse_id: site.id }, controller.signal)
    if (!controller.signal.aborted) detail.value = data
  } catch (error) {
    if (!controller.signal.aborted) detailError.value = error.message
  }
})
</script>

<template>
  <section class="integrated" aria-labelledby="integrated-stock-title">
    <form class="stock-controls" @submit.prevent="search = input">
      <h3 id="integrated-stock-title">LOT 통합 재고</h3>
      <select v-model="filter" aria-label="LOT 재고 상태">
        <option value="all">전체 상태</option>
        <option value="out">품절</option>
        <option value="low">부족 · 1~10개</option>
      </select>
      <input v-model="input" type="search" maxlength="100" aria-label="LOT 상품 검색" placeholder="상품명 · 브랜드 · 상품 ID">
      <button type="submit">검색</button>
    </form>
    <p v-if="pending" role="status">통합 재고를 불러오는 중입니다.</p>
    <p v-if="failure" role="alert">{{ failure }}</p>
    <template v-if="result">
      <p v-if="!result.items.length" role="status">조건에 맞는 LOT 재고가 없습니다.</p>
      <div v-else class="lot-table">
        <table aria-label="거점별 LOT 재고">
          <thead><tr><th>상품</th><th>재고</th><th>상태</th><th>집계 시각</th><th>다른 거점</th></tr></thead>
          <tbody><tr v-for="item in result.items" :key="item.product_id">
            <td>{{ item.product_name }} <small>#{{ item.product_id }}</small></td>
            <td>{{ format(item.quantity) }}개</td>
            <td :data-stock-status="item.status">{{ statuses[item.status] }}</td>
            <td>{{ date.format(new Date(item.as_of)) }}</td>
            <td><button :aria-pressed="selected?.product_id === item.product_id" @click="selected = selected?.product_id === item.product_id ? null : item">비교</button></td>
          </tr></tbody>
        </table>
      </div>
      <div v-if="pageCount > 1" class="stock-pages">
        <button :disabled="page === 0" @click="page--">이전</button>{{ page + 1 }} / {{ pageCount }}
        <button :disabled="page + 1 >= pageCount" @click="page++">다음</button>
      </div>
    </template>
    <div v-if="selected" class="comparison">
      <h4>{{ selected.product_name }} 거점 비교</h4>
      <p v-if="detailError" role="alert">{{ detailError }}</p>
      <p v-else-if="!detail" role="status">거점 재고를 불러오는 중입니다.</p>
      <template v-else>
        <p>전국 합계 <strong>{{ format(detail.total_quantity) }}개</strong></p>
        <h5>가까운 보유 매장</h5>
        <p v-if="!detail.nearby_stores.length">재고를 보유한 다른 매장을 찾지 못했습니다.</p>
        <ul v-else>
          <li v-for="store in detail.nearby_stores" :key="store.warehouse_id">
            {{ store.name }} · {{ format(store.quantity) }}개<span v-if="store.distance_km != null"> · {{ store.distance_km }}km</span>
          </li>
        </ul>
        <details>
          <summary>전체 매장·물류센터 재고</summary>
          <ul><li v-for="location in detail.locations" :key="location.warehouse_id">
            {{ location.name }} · {{ format(location.quantity) }}개 · {{ statuses[location.status] }}
          </li></ul>
        </details>
      </template>
    </div>
  </section>
</template>

<style scoped>
.integrated {margin:16px 0 20px;padding:14px 16px;border:1px solid #dce7d8;border-radius:14px;background:#f9fcf8}
.stock-controls,.stock-pages {display:flex;align-items:center;flex-wrap:wrap;gap:8px}
.stock-controls h3 {font-size:17px;margin:0 auto 0 0}
.stock-controls input {min-width:120px}
.lot-table {margin-top:10px;overflow:auto}
.lot-table th,.lot-table td {padding:8px;text-align:left;white-space:nowrap}
.lot-table th {background:#eef5eb}
.lot-table small {color:#536652}
.stock-pages {justify-content:center;margin:8px 0 0}
[data-stock-status='out'] {color:#a52236;font-weight:700}
[data-stock-status='low'] {color:#895000;font-weight:700}
.comparison {border-top:1px solid #dce7d8;margin-top:10px}
.comparison h4,.comparison h5 {margin:10px 0 4px}
.comparison ul {margin:6px 0;padding-left:20px;max-height:225px;overflow:auto}
.comparison li {padding:2px 0}
</style>
