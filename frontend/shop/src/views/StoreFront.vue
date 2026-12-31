<script setup>
import { onUnmounted, ref } from 'vue'
import { onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import BeautyShop from './BeautyShop.vue'
import { catalogComplete, installCatalog, installCategories, installStores } from '../services/catalog'
import { menuCategories } from '../services/category_menu'
import { findBanner } from '../services/banner_catalog'
import brandMark from '../assets/omni_favicon.svg'

const route = useRoute()
const router = useRouter()
// 상품 전체를 참조하는 패널·기획전·찜은 진입할 때에만 기존 데이터를 준비한다.
function needsCatalog({query}) {
  return Boolean(query.page || findBanner(query.banner) || query.list === '찜한 상품')
}
if (!catalogComplete.value) installCategories(menuCategories)
const ready = ref(catalogComplete.value || !needsCatalog(route))
const error = ref(false)
const progress = ref(0)
const loading = ref(false)
let controller
let destination

onUnmounted(() => {
  controller?.abort()
})

async function load(to) {
  controller?.abort()
  destination = to.fullPath
  error.value = false
  loading.value = false
  if (catalogComplete.value || !needsCatalog(to)) {
    ready.value = true
    return true
  }
  controller = new AbortController()
  const {signal} = controller
  loading.value = true
  progress.value = 0
  try {
    const response = await fetch('/api/v1/user/products', { cache: 'no-store', signal })
    if (!response.ok) throw new Error('상품 목록 요청에 실패했습니다.')
    progress.value = 50
    const { data } = await response.json()
    if (signal.aborted) return false
    installCatalog(data)
    if (data.stores) installStores(data.stores)
    progress.value = 100
    ready.value = true
    return true
  } catch {
    if (!signal.aborted) error.value = true
    return false
  } finally {
    if (!signal.aborted) loading.value = false
  }
}
if (!ready.value) load(route)
onBeforeRouteUpdate(load)
</script>
<template>
  <BeautyShop v-if="ready" />
  <section v-else class="startup" aria-labelledby="startup-title">
    <div class="startup-panel">
      <img class="startup-mark" :src="brandMark" alt="" width="48" height="48" />
      <h2 id="startup-title">엄니도영<span aria-hidden="true"></span></h2>
      <div v-if="error" class="startup-error">
        <p role="alert">상품을 불러오지 못했어요.</p>
        <button type="button" @click="load(route)">다시 시도</button>
      </div>
      <div v-else class="startup-progress">
        <div class="startup-progress-label">
          <span id="startup-progress-label">상품을 불러오는 중</span>
          <strong aria-hidden="true">{{ progress }}%</strong>
        </div>
        <div
          class="startup-track"
          role="progressbar"
          aria-labelledby="startup-progress-label"
          aria-valuemin="0"
          aria-valuemax="100"
          :aria-valuenow="progress"
        >
          <div class="startup-fill" :style="{ width: progress + '%' }"></div>
        </div>
      </div>
    </div>
  </section>
  <div v-if="ready && (loading || error)" class="transitionStatus" role="status">
    <template v-if="error">
      상품을 불러오지 못했어요.
      <button type="button" @click="router.push(destination)">다시 시도</button>
      <button type="button" @click="error = false">닫기</button>
    </template>
    <template v-else>상품을 불러오는 중입니다.</template>
  </div>
</template>

<style scoped>
.transitionStatus {
  position: fixed;
  z-index: 1000;
  bottom: 24px;
  left: 50%;
  transform: translateX(-50%);
  padding: 12px 20px;
  border-radius: 12px;
  background: #142c24;
  color: white;
}
.startup {
  position: fixed;
  inset: 0;
  display: grid;
  place-items: center;
  overflow: auto;
  padding: 24px;
  background: radial-gradient(ellipse at 50% 12%, #e5f6e8, transparent 65%), #f6f9f5;
  color: #142c24;
  font-family: 'Pretendard Variable', system-ui, sans-serif;
}

.startup-panel {
  box-sizing: border-box;
  width: min(100%, 380px);
  padding: clamp(28px, 8vw, 44px);
  border: 1px solid #dbe9df;
  border-radius: 28px;
  background: #fff;
  box-shadow: 0 20px 56px #163b2410;
  text-align: center;
}

.startup-mark {
  display: block;
  margin: 0 auto 12px;
}

.startup h2 {
  margin: 0;
  font-size: clamp(29px, 7vw, 42px);
  font-weight: 850;
  line-height: 1.15;
  letter-spacing: -.075em;
}

.startup h2 span {
  display: inline-block;
  width: 8px;
  height: 8px;
  margin-left: 5px;
  border-radius: 50%;
  background: #00af83;
}

.startup-progress,
.startup-error {
  margin-top: 32px;
  font-size: 14px;
}

.startup-progress-label {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 9px;
  color: #496159;
}

.startup-progress-label strong {
  color: #006b53;
  font-variant-numeric: tabular-nums;
}

.startup-track {
  height: 8px;
  overflow: hidden;
  border-radius: 999px;
  background: #e8f1ec;
}

.startup-fill {
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #008568, #40b878);
  transition: width 160ms ease-out;
}

.startup-error button {
  margin-top: 12px;
  padding: 10px 18px;
  border: 0;
  border-radius: 999px;
  background: #00775b;
  color: #fff;
  font: inherit;
  font-weight: 700;
  cursor: pointer;
}

.startup-error button:focus-visible {
  outline: 2px solid #00775b;
  outline-offset: 3px;
}

@media (prefers-reduced-motion: reduce) {
  .startup-fill { transition: none; }
}
</style>
