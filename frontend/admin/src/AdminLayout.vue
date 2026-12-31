<script setup>
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getFacility } from './shared/simulation'
import { warehouseUrl } from './shared/virtual_warehouse'
import { admin, checkSession, expired, locked, logout, takeChangedNotice, verification } from './shared/admin_api'
import BrandMark from './BrandMark.vue'
import LoginDialog from './login/LoginDialog.vue'
import VerifyDialog from './login/VerifyDialog.vue'
import './admin.css'

const route = useRoute()
const router = useRouter()
const busy = ref(false)
const notice = ref('')
const changed = ref(takeChangedNotice())

// 가린 화면은 입력 위치를 잃으므로, 다시 보일 때 쓰던 칸으로 돌려놓는다.
let typing
watch(locked, on => { if (on) typing = document.activeElement })
watch(locked, on => { if (!on) typing?.focus() }, { flush: 'post' })

async function retry() {
  busy.value = true
  notice.value = ''
  try {
    if (!await checkSession()) await router.replace({ name: 'login', query: { next: route.fullPath } })
  } catch {
    notice.value = '아직 연결되지 않습니다. 잠시 후 다시 시도해 주세요.'
  } finally { busy.value = false }
}

async function leave() {
  busy.value = true
  notice.value = ''
  try {
    await logout()
  } catch {
    notice.value = '로그아웃하지 못했습니다. 다시 시도해 주세요.'
    busy.value = false
  }
}
</script>

<template>
  <div class="admin">
    <header>
      <div class="bar">
        <strong class="brand"><BrandMark/>OMNI</strong>
        <nav aria-label="관리자 메뉴">
          <RouterLink v-for="(label, name) in {network:'전국 물류 네트워크', analytics:'데이터 분석', orders:'주문 관리', inquiries:'문의 관리', products:'상품 등록'}"
            :key="name" :to="{ name, query: { facility: getFacility($route.query.facility)?.id } }"
            :class="{ 'router-link-active': $route.path.startsWith(`/admin/${name}`) }">
            {{ label }}
          </RouterLink>
          <a :href="warehouseUrl()" target="_blank" rel="noopener" title="새 탭에서 열립니다.">가상 물류센터 ↗</a>
          <RouterLink :to="{ name: 'store-simulations' }">오프라인 매장</RouterLink>
        </nav>
        <span class="demo">시뮬레이션</span>
        <div v-if="admin" class="account">
          <span :title="admin.name">{{ admin.name }}</span>
          <button type="button" :disabled="busy" @click="leave">로그아웃</button>
        </div>
      </div>
    </header>
    <div class="workspace" :class="{ locked }">
      <p v-if="admin && changed" class="changed" role="status">
        로그인한 계정이 바뀌어 이전 화면의 내용을 비웠습니다. <button type="button" @click="changed = false">확인</button>
      </p>
      <p v-if="admin && notice" class="alarm" role="alert">{{ notice }}</p>
      <RouterView v-if="admin" />
      <section v-else class="panel pad offline">
        <h1>관리자 서비스에 연결하지 못했습니다</h1>
        <p role="status">{{ notice || '로그인 상태를 확인할 수 없습니다. 잠시 후 다시 시도해 주세요.' }}</p>
        <button type="button" :disabled="busy" @click="retry">{{ busy ? '확인 중…' : '다시 시도' }}</button>
      </section>
    </div>
    <LoginDialog v-if="expired" />
    <VerifyDialog v-else-if="admin && verification === 'failed'" />
  </div>
</template>
