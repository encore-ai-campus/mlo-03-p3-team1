<script setup>
import { computed, ref, watch } from 'vue'
import { adminRequest, renewals } from '../shared/admin_api'
import { sceneDimensions, storeScenePath, storeSizes, visitorLimit } from '@offline_store/src/store_scene'

const props = defineProps({ site: { type: Object, required: true }, settingsVersion: Number })
const draft = ref(null)
const saved = ref(null)
const revision = ref(0)
const saving = ref(false)
const error = ref('')
const notice = ref('')
const reload = ref(0)
let controller

const storeCode = computed(() => encodeURIComponent(props.site.id))
const frameSrc = computed(() => `/assets/offline_store.html?warehouse_id=${storeCode.value}&scene=${revision.value}`)
const valid = computed(() => Number.isInteger(draft.value?.visitor_count)
  && draft.value.visitor_count >= 0 && draft.value.visitor_count <= visitorLimit)
const changed = computed(() => draft.value?.size !== saved.value?.size
  || draft.value?.visitor_count !== saved.value?.visitor_count)

function accept(scene) {
  saved.value = scene
  draft.value = { ...scene }
}

watch([() => props.site.id, () => props.settingsVersion, renewals, reload], async ([id], _, cleanup) => {
  const request = new AbortController()
  controller = request
  cleanup(() => request.abort())
  error.value = ''
  notice.value = ''
  saved.value = draft.value = null
  saving.value = false
  try {
    const scene = await adminRequest(storeScenePath(id), undefined, request.signal)
    if (!request.signal.aborted) {
      accept(scene)
      revision.value++
    }
  } catch (failure) {
    if (!request.signal.aborted) error.value = failure.message
  }
}, { immediate: true })

async function save() {
  if (saving.value || !valid.value || !changed.value) return
  const { signal } = controller
  saving.value = true
  error.value = ''
  notice.value = ''
  try {
    const scene = await adminRequest('/api/v1/admin/inventory/store-scenes/' + storeCode.value, draft.value, signal)
    if (!signal.aborted) {
      accept(scene)
      revision.value++
      notice.value = '3D 매장 설정을 저장했습니다.'
    }
  } catch (failure) {
    if (!signal.aborted) error.value = failure.message
  } finally {
    if (!signal.aborted) saving.value = false
  }
}
</script>

<template>
  <section class="store-preview" aria-labelledby="store-preview-title">
    <h3 id="store-preview-title">{{ site.name }} 3D 매장</h3>
    <form v-if="draft" class="scene-settings" @submit.prevent="save">
      <label>매장 규모
        <select v-model="draft.size" :disabled="saving">
          <option v-for="(size, id) in storeSizes" :key="id" :value="id">
            {{ size.label }} · {{ sceneDimensions(id) }}
          </option>
        </select>
      </label>
      <label>이 매장의 가상 방문 고객 수
        <input v-model.number="draft.visitor_count" type="number" min="0" :max="visitorLimit"
          step="1" required :disabled="saving">
      </label>
      <button type="submit" :disabled="saving || !valid || !changed">{{ saving ? '저장 중…' : '설정 저장' }}</button>
    </form>
    <p v-else-if="!error" role="status">매장 설정을 불러오는 중입니다.</p>
    <p v-if="error" role="alert">{{ error }} <button v-if="!draft" type="button" @click="reload++">다시 시도</button></p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <iframe :src="frameSrc" :title="`${site.name} 3D 매장 재고`" loading="lazy" allowfullscreen></iframe>
  </section>
</template>

<style scoped>
.store-preview {margin-top:24px}
h3 {margin:0 0 10px;font-size:18px}
.scene-settings {display:flex;flex-wrap:wrap;align-items:end;gap:10px 16px;margin-bottom:10px}
label {display:grid;gap:4px;font-size:13px}
input,select,button {font:inherit;color:inherit;background:#fff;border:1px solid #c8d8c6;border-radius:8px;padding:7px 10px}
input {width:90px}
button {background:#edf5e9;font-weight:700;cursor:pointer}
button:disabled {opacity:.55;cursor:default}
[role="alert"] {color:#9e2d3d}
iframe {display:block;width:100%;height:clamp(380px,62dvh,640px);border:1px solid #d8e2d5;border-radius:14px;background:#edf1eb}
</style>
