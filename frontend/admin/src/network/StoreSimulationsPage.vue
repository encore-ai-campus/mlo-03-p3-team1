<script setup>
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { adminRequest, renewals } from '../shared/admin_api'
import { sceneDimensions, storeSizes, visitorLimit } from '@offline_store/src/store_scene'

const api = '/api/v1/admin/inventory/store-scenes'
const route = useRoute()
const stores = ref([])
const search = ref('')
const page = ref(1)
const pageSize = 12
const selectedId = ref('')
const bulkCount = ref('')
const draft = ref(null)
const loading = ref(false)
const pending = ref(false)
const error = ref('')
const notice = ref('')
const controller = new AbortController()
onUnmounted(() => controller.abort())

const selected = computed(() => stores.value.find(store => store.warehouse_id === selectedId.value))
const runningCount = computed(() => stores.value.filter(store => store.running).length)
const filtered = computed(() => {
  const q = search.value.trim().toLowerCase()
  return stores.value.filter(store => (store.name + ' ' + store.warehouse_id).toLowerCase().includes(q))
})
const pages = computed(() => Math.max(1, Math.ceil(filtered.value.length / pageSize)))
const shown = computed(() => filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize))
const validCount = count => Number.isInteger(count) && count >= 0 && count <= visitorLimit
watch(search, () => { page.value = 1 })
watch(pages, n => { page.value = Math.min(page.value, n) })
watch(() => route.query.facility, code => {
  selectedId.value = typeof code === 'string' ? code : ''
  search.value = selectedId.value
}, { immediate: true })
watch(selected, store => {
  draft.value = store ? { size: store.size, visitor_count: store.visitor_count } : null
}, { immediate: true })

async function load() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    stores.value = await adminRequest(api, undefined, controller.signal)
  } catch (failure) {
    if (!controller.signal.aborted) error.value = failure.message
  } finally {
    loading.value = false
  }
}
watch(renewals, load, { immediate: true })

function select(store) {
  selectedId.value = store.warehouse_id
  notice.value = ''
}

async function change(path, body, onSuccess) {
  if (pending.value || loading.value) return
  pending.value = true
  error.value = notice.value = ''
  try {
    onSuccess(await adminRequest(api + path, body, controller.signal))
  } catch (failure) {
    if (!controller.signal.aborted) error.value = failure.message
  } finally {
    pending.value = false
  }
}

function updateSelected(scene) {
  const index = stores.value.findIndex(store => store.warehouse_id === selectedId.value)
  if (index !== -1) stores.value[index] = { ...stores.value[index], ...scene }
}

function saveSelected() {
  if (!draft.value || !validCount(draft.value.visitor_count)) return
  change('/' + encodeURIComponent(selectedId.value), draft.value, scene => {
    updateSelected(scene)
    notice.value = '매장 설정을 저장했습니다.'
  })
}

function setSelectedStatus(running) {
  change('/' + encodeURIComponent(selectedId.value) + '/simulation', { running }, scene => {
    updateSelected(scene)
    notice.value = running ? '이 매장의 시뮬레이션을 시작했습니다.' : '이 매장의 시뮬레이션을 중지했습니다.'
  })
}

function setAllVisitors() {
  const count = bulkCount.value
  if (!validCount(count) || !window.confirm('전체 매장의 가상 방문 고객 수를 ' + count + '명으로 바꿀까요?')) return
  change('/visitors/all', { visitor_count: count }, result => {
    stores.value = stores.value.map(store => ({ ...store, visitor_count: result.visitor_count }))
    notice.value = result.store_count.toLocaleString('ko-KR') + '곳에 ' + result.visitor_count + '명으로 저장했습니다.'
  })
}

function setAllStatus(running) {
  const action = running ? '시작' : '중지'
  if (!window.confirm('전체 매장 시뮬레이션을 ' + action + '할까요?')) return
  change('/simulation/all', { running }, result => {
    stores.value = stores.value.map(store => ({ ...store, running: result.running }))
    notice.value = result.store_count.toLocaleString('ko-KR') + '곳의 시뮬레이션을 ' + action + '했습니다.'
  })
}
</script>

<template>
  <section class="simulation-manager">
    <h1>오프라인 매장 시뮬레이션 관리</h1>
    <p v-if="error" role="alert">{{ error }} <button type="button" @click="load">다시 조회</button></p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <section class="sheet" aria-labelledby="all-stores-title">
      <div class="heading">
        <h2 id="all-stores-title">전체 매장</h2>
        <span v-if="stores.length">총 {{ stores.length.toLocaleString('ko-KR') }}곳 · 실행 {{ runningCount.toLocaleString('ko-KR') }}곳 · 중지 {{ (stores.length - runningCount).toLocaleString('ko-KR') }}곳</span>
      </div>
      <div class="actions">
        <button type="button" :disabled="pending || loading || !stores.length || runningCount === stores.length" @click="setAllStatus(true)">전체 시작</button>
        <button type="button" :disabled="pending || loading || !runningCount" @click="setAllStatus(false)">전체 중지</button>
        <form @submit.prevent="setAllVisitors">
          <label>매장당 가상 방문 고객
            <input v-model.number="bulkCount" type="number" min="0" :max="visitorLimit" step="1" required :disabled="pending">
          </label>
          <button type="submit" :disabled="pending || loading || !stores.length || !validCount(bulkCount)">고객 수 전체 적용</button>
        </form>
      </div>
    </section>
    <div class="store-grid">
      <section class="sheet" aria-labelledby="store-list-title">
        <h2 id="store-list-title">지점별 설정</h2>
        <label class="search">매장 검색
          <input v-model="search" type="search" placeholder="매장명 또는 지점 ID">
        </label>
        <p v-if="loading" role="status">매장 목록을 불러오는 중입니다.</p>
        <p v-else-if="!shown.length">검색 결과가 없습니다.</p>
        <ul class="stores">
          <li v-for="store in shown" :key="store.warehouse_id">
            <button type="button" :aria-pressed="store.warehouse_id === selectedId" :disabled="pending" @click="select(store)">
              <strong>{{ store.name }}</strong>
              <span>{{ storeSizes[store.size].label }} · {{ store.visitor_count }}명 · {{ store.running ? '실행 중' : '중지' }}</span>
            </button>
          </li>
        </ul>
        <nav v-if="pages > 1" class="pager" aria-label="매장 목록 페이지">
          <button type="button" :disabled="page === 1" @click="page--">이전</button>
          <span>검색 {{ filtered.length.toLocaleString('ko-KR') }}곳 · {{ page }} / {{ pages }}</span>
          <button type="button" :disabled="page === pages" @click="page++">다음</button>
        </nav>
      </section>
      <section v-if="selected && draft" class="sheet settings" aria-labelledby="selected-store-title">
        <h2 id="selected-store-title">{{ selected.name }}</h2>
        <div class="actions">
          <span class="status">{{ selected.running ? '실행 중' : '중지' }}</span>
          <button type="button" :disabled="pending" @click="setSelectedStatus(!selected.running)">{{ selected.running ? '이 매장 중지' : '이 매장 시작' }}</button>
        </div>
        <form @submit.prevent="saveSelected">
          <label>매장 규모
            <select v-model="draft.size" :disabled="pending">
              <option v-for="(size, code) in storeSizes" :key="code" :value="code">{{ size.label }} · {{ sceneDimensions(code) }}</option>
            </select>
          </label>
          <label>가상 방문 고객
            <input v-model.number="draft.visitor_count" type="number" min="0" :max="visitorLimit" step="1" required :disabled="pending">
          </label>
          <button type="submit" :disabled="pending || !validCount(draft.visitor_count)
            || (draft.size === selected.size && draft.visitor_count === selected.visitor_count)">지점 설정 저장</button>
        </form>
        <a :href="'/assets/offline_store.html?warehouse_id=' + encodeURIComponent(selected.warehouse_id)"
          target="_blank" rel="noopener">3D 매장 열기 ↗</a>
      </section>
    </div>
  </section>
</template>

<style scoped>
.simulation-manager { max-width: 1160px; margin: 0 auto; }
h1 { margin: 8px 0 18px; font-size: clamp(22px, 3vw, 30px); }
h2 { margin: 0 0 12px; font-size: 17px; }
.sheet { padding: 18px; margin: 0 0 14px; background: #fff; border: 1px solid #d8e2d5; border-radius: 14px; }
.heading, .actions, form, .pager { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: end; }
.heading { align-items: baseline; }
.store-grid { display: grid; grid-template-columns: minmax(280px, 3fr) minmax(235px, 2fr); gap: 14px; align-items: start; }
.settings form { margin: 16px 0; }
label { display: grid; gap: 5px; font-size: 13px; }
input, select, button { font: inherit; color: inherit; border: 1px solid #c8d8c6; border-radius: 7px; padding: 7px 10px; background: #fff; }
input[type=number] { width: 88px; }
button { background: #edf5e9; cursor: pointer; font-weight: 600; }
button:disabled { opacity: .55; cursor: default; }
.stores { padding: 0; margin: 10px 0; list-style: none; }
.stores button { width: 100%; margin: 3px 0; background: #fff; text-align: left; display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 10px; }
.stores button[aria-pressed=true] { background: #e2efdb; border-color: #639553; }
.stores span, .status, .heading span { color: #4a5c47; font-size: 13px; }
.pager { align-items: center; justify-content: center; }
[role=alert] { color: #9e2d3d; }
@media (max-width: 730px) { .store-grid { grid-template-columns: 1fr; } }
</style>
