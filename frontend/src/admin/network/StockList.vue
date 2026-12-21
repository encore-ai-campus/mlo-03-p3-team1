<script setup>
import { computed, ref, watch } from 'vue'
import { request } from './warehouse'
import { format } from '../shared/simulation'

const props = defineProps(['site', 'token', 'product'])
const rows = ref([])
const error = ref('')
const busy = ref(false)
const limit = ref(6)
const items = computed(() => props.product ? rows.value.filter(p => p.id === props.product.id) : rows.value)

watch(() => [props.site, props.token], async ([site, token], _, cleanup) => {
  const controller = new AbortController()
  cleanup(() => controller.abort())
  rows.value = []
  limit.value = 6
  error.value = ''
  busy.value = true
  try {
    const result = await request('/' + encodeURIComponent(site) + '/stock', token, controller.signal)
    if (!controller.signal.aborted) rows.value = result
  } catch (e) {
    if (!controller.signal.aborted) error.value = e.message
  } finally {
    if (!controller.signal.aborted) busy.value = false
  }
}, { immediate: true })
</script>

<template>
  <section class="stock-list">
    <h3>상품별 재고 · {{items.length}}종</h3>
    <p v-if="busy">재고 조회 중…</p>
    <p v-else-if="error" role="alert">{{error}}</p>
    <p v-else-if="!items.length">보유 상품이 없습니다.</p>
    <template v-else>
      <div v-for="p in items.slice(0,limit)" :key="p.id">
        <span>{{p.name}}</span>
        <strong>{{format(p.quantity)}}개<small>전체 {{format(p.total)}}개</small></strong>
      </div>
      <button v-if="items.length>limit" @click="limit+=12">상품 더 보기</button>
    </template>
  </section>
</template>
