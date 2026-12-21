<script setup>
import { ref, watch } from 'vue'
import { request } from './warehouse'
import { format } from '../shared/simulation'

const props = defineProps(['token'])
const product = defineModel()
const query = ref('')
const options = ref([])
const loading = ref(false)
const error = ref('')
const chosen = ref(null)

watch([query, chosen], ([value, id], _, cleanup) => {
  const controller = new AbortController()
  const signal = controller.signal
  options.value = []
  error.value = ''
  loading.value = Boolean(id || value.trim())
  const timer = setTimeout(async () => {
    if (!loading.value) return
    try {
      const path = id ? '/products/' + id : '/products?q=' + encodeURIComponent(value.trim())
      const data = await request(path, props.token, signal)
      if (signal.aborted) return
      if (id) {
        product.value = { ...data, quantities: new Map(data.allocations.map(a => [a.id, a.quantity])) }
        query.value = ''
        chosen.value = null
      } else options.value = data
    } catch (e) {
      if (!signal.aborted) error.value = e.message
    } finally {
      if (!signal.aborted) loading.value = false
    }
  }, id ? 0 : 250)
  cleanup(() => { clearTimeout(timer); controller.abort() })
})
</script>

<template>
  <div class="inventory-search">
    <template v-if="product">
      <button type="button" @click="product=null" aria-label="상품 필터 해제">{{product.name}} ×</button>
      <p>총재고 {{format(product.total)}}개 · 모의 배분 {{format(product.allocations.reduce((n,a)=>n+a.quantity,0))}}개</p>
    </template>
    <template v-else>
      <input type="search" v-model="query" maxlength="100" placeholder="상품명 · 브랜드 · 상품 ID" aria-label="상품별 재고 검색"
        @input="chosen=null" @keydown.esc="query=''" @keydown.enter="options.length && (chosen=options[0].id)">
      <div v-if="query.trim()" class="results">
        <p v-if="error" role="alert">{{error}}</p>
        <p v-else-if="loading">상품 조회 중…</p>
        <p v-else-if="!options.length">일치하는 상품이 없습니다.</p>
        <button v-for="p in options" :key="p.id" @click="chosen=p.id">{{p.name}} <small>{{format(p.total)}}개</small></button>
      </div>
    </template>
  </div>
</template>
