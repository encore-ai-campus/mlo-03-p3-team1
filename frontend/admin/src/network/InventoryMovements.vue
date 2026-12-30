<script setup>
import { ref, watch } from 'vue'
import { adminRequest, renewals } from '../shared/admin_api'
import { format } from '../shared/simulation'

const props = defineProps(['warehouseId', 'productId'])
const size = 50
const page = ref(0)
const items = ref([])
const pending = ref(false)
const failure = ref('')
const date = new Intl.DateTimeFormat('ko-KR', {
  timeZone: 'Asia/Seoul', dateStyle: 'short', timeStyle: 'medium',
})

watch(() => [props.warehouseId, props.productId], () => { page.value = 0 })
watch(() => [props.warehouseId, props.productId, renewals.value, page.value],
  async ([warehouse, product, , index], _, cleanup) => {
    const controller = new AbortController()
    cleanup(() => controller.abort())
    const query = new URLSearchParams({ warehouse_id: warehouse, limit: size + 1, offset: index * size })
    if (product) query.set('product_id', product)
    pending.value = true
    failure.value = ''
    try {
      const rows = await adminRequest('/api/v1/admin/inventory/movements?' + query, undefined, controller.signal)
      if (!controller.signal.aborted) items.value = rows
    } catch (error) {
      if (!controller.signal.aborted) failure.value = error.message
    } finally {
      if (!controller.signal.aborted) pending.value = false
    }
  }, { immediate: true })
</script>

<template>
  <p v-if="pending" role="status">입출고 내역을 불러오는 중입니다.</p>
  <p v-else-if="failure" role="alert">{{ failure }}</p>
  <p v-else-if="!items.length" role="status">입출고 내역이 없습니다.</p>
  <table v-else aria-label="입출고 내역">
    <thead><tr><th>처리 일시 (KST)</th><th>사유</th><th>상품</th><th>증감 수량</th><th>이동 ID</th></tr></thead>
    <tbody>
      <tr v-for="row in items.slice(0, size)" :key="row.movement_id">
        <td>{{ date.format(new Date(/[zZ]|[+-]\d\d:\d\d$/.test(row.created_at) ? row.created_at : row.created_at + 'Z')) }}</td>
        <td>{{ row.reason }}</td>
        <td>{{ row.product_name || '상품' }} #{{ row.product_id }}</td>
        <td>{{ row.quantity > 0 ? '+' : '' }}{{ format(row.quantity) }}</td>
        <td>{{ row.transfer_id || '—' }}</td>
      </tr>
    </tbody>
  </table>
  <nav v-if="page || (!pending && !failure && items.length > size)" aria-label="입출고 내역 페이지">
    <button :disabled="pending || page === 0" @click="page--">이전</button>
    {{ page + 1 }}페이지
    <button :disabled="pending || !!failure || items.length <= size" @click="page++">다음</button>
  </nav>
</template>

<style scoped>
table { width:100%; border-collapse:collapse }
th, td { padding:.65rem; text-align:left; border-bottom:1px solid #dce7df }
nav { display:flex; gap:.8rem; align-items:center; margin-top:1rem }
td:last-child { overflow-wrap:anywhere }
</style>
