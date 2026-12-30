<script setup>
import { computed, ref, watch } from 'vue'
import InventoryFilter from './InventoryFilter.vue'
import { manageLotStock } from './warehouse'

const props = defineProps(['site', 'facilities', 'initialProduct'])
const emit = defineEmits(['changed'])
const storageTypes = ['중앙 물류센터', '지역 물류센터', '오프라인 매장']
const actions = computed(() => props.site.type === '중앙 물류센터'
  ? [['transfer', '거점 이동'], ['receipt', '입고'], ['issue', '출고']] : [['transfer', '거점 이동']])
const destinations = computed(() => props.facilities.filter(place =>
  place.id !== props.site.id && storageTypes.includes(place.type)))
const product = ref(props.initialProduct || null)
const action = ref('transfer')
const destination = ref('')
const quantity = ref(null)
const pending = ref(false)
const failure = ref('')
const result = ref(null)
let requestId = null

watch([action, destination, product, quantity], () => {
  requestId = null
  failure.value = ''
  result.value = null
}, { flush: 'sync' })

async function submit() {
  if (!product.value || (action.value === 'transfer' && !destination.value)) return
  if (pending.value || !Number.isInteger(quantity.value) || quantity.value < 1 || quantity.value > 1000000) return
  requestId ||= crypto.randomUUID()
  const body = {
    request_id: requestId,
    action: action.value,
    warehouse_id: props.site.id,
    product_id: product.value.id,
    quantity: quantity.value,
  }
  if (action.value === 'transfer') body.to_warehouse_id = destination.value
  pending.value = true
  failure.value = ''
  try {
    const saved = await manageLotStock(body)
    quantity.value = null
    requestId = null
    result.value = saved
    emit('changed')
  } catch (error) {
    failure.value = error.message
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <section v-if="storageTypes.includes(site.type)" class="operation" aria-label="재고 관리">
    <h3>재고 관리</h3>
    <form @submit.prevent="submit">
      <fieldset :disabled="pending">
        <label>작업
          <select v-model="action">
            <option v-for="[id, label] in actions" :key="id" :value="id">{{ label }}</option>
          </select>
        </label>
        <div class="product"><InventoryFilter v-model="product"/></div>
        <label v-if="action === 'transfer'">도착 거점
          <select v-model="destination" required>
            <option value="">도착 거점 선택</option>
            <option v-for="place in destinations" :key="place.id" :value="place.id">{{ place.name }} · {{ place.id }}</option>
          </select>
        </label>
        <label>수량 <input v-model.number="quantity" type="number" min="1" max="1000000" step="1" required></label>
        <button type="submit" :disabled="!product || (action === 'transfer' && !destination)">
          {{ pending ? '반영 중…' : '재고 반영' }}
        </button>
      </fieldset>
    </form>
    <p v-if="failure" role="alert">{{ failure }}</p>
    <div v-if="result" role="status">
      <p>{{ result.reason }}을 반영했습니다.</p>
      <ul><li v-for="row in result.changes" :key="row.warehouse_id">
        {{ row.warehouse_id }} · 현재 {{ row.stock }}개 · 이력 {{ row.movement_id }}
      </li></ul>
    </div>
  </section>
</template>

<style scoped>
.operation { border:1px solid #dce7df; border-radius:12px; padding:1rem; margin-block:1rem }
h3 { margin:0 0 .75rem }
fieldset { display:flex; align-items:end; flex-wrap:wrap; gap:.75rem; border:0; padding:0; margin:0 }
label { display:grid; gap:.25rem }
.product { min-width:14rem }
input[type=number] { width:8rem }
button, input, select { padding:.5rem .65rem }
</style>
