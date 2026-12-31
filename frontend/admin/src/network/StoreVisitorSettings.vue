<script setup>
import { computed, onUnmounted, ref } from 'vue'
import { adminRequest } from '../shared/admin_api'
import { visitorLimit } from '@offline_store/src/store_scene'

const emit = defineEmits(['saved'])
const input = ref('')
const result = ref(null)
const failure = ref('')
const pending = ref(false)
const controller = new AbortController()
const valid = computed(() => Number.isInteger(input.value) && input.value >= 0 && input.value <= visitorLimit)
onUnmounted(() => controller.abort())

async function save() {
  if (!valid.value || pending.value) return
  const count = input.value
  if (!window.confirm('전국 오프라인 매장의 가상 방문 고객 수를 ' + count + '명으로 바꿀까요?')) return
  pending.value = true
  failure.value = ''
  result.value = null
  try {
    result.value = await adminRequest('/api/v1/admin/inventory/store-scenes/visitors/all',
      { visitor_count: count }, controller.signal)
    emit('saved')
  } catch (error) {
    if (!controller.signal.aborted) failure.value = error.message
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <details class="store-visitors">
    <summary>전체 매장 가상 방문 고객 수</summary>
    <form @submit.prevent="save">
      <label for="bulk-store-visitors">매장당 고객 수</label>
      <input id="bulk-store-visitors" v-model.number="input" type="number" min="0"
        :max="visitorLimit" step="1" required :disabled="pending">
      <button type="submit" :disabled="pending || !valid">{{ pending ? '저장 중…' : '전국 매장에 적용' }}</button>
    </form>
    <p v-if="result" role="status">{{ result.store_count.toLocaleString('ko-KR') }}곳에 {{ result.visitor_count }}명으로 저장했습니다.</p>
    <p v-if="failure" role="alert">{{ failure }}</p>
  </details>
</template>

<style scoped>
.store-visitors { margin: 0 0 10px; padding: 9px 10px; border: 1px solid #d8e2d5; border-radius: 8px; }
summary { cursor: pointer; font-size: 13px; font-weight: 700; }
form { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 8px; font-size: 13px; }
input { width: 56px; }
input, button { font: inherit; padding: 5px 7px; border: 1px solid #c8d8c6; border-radius: 6px; }
button { background: #edf5e9; cursor: pointer; }
button:disabled { opacity: .55; cursor: default; }
p { margin: 6px 0 0; font-size: 12px; }
[role="alert"] { color: #9e2d3d; }
</style>
