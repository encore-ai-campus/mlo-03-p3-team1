<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getFacility } from './shared/simulation'
import { admin, checkSession, expired, logout } from './shared/admin_api'
import BrandMark from './BrandMark.vue'
import LoginDialog from './login/LoginDialog.vue'
import './admin.css'

const route = useRoute()
const router = useRouter()
const busy = ref(false)
const notice = ref('')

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
    // 페이지를 새로 열어 화면에 남아 있던 주문·문의 내용을 모두 비운다.
    location.replace('/admin/login')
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
        </nav>
        <span class="demo">시뮬레이션</span>
        <div v-if="admin" class="account">
          <span>{{ admin.name }}</span>
          <button type="button" :disabled="busy" @click="leave">로그아웃</button>
        </div>
      </div>
    </header>
    <div class="workspace">
      <p v-if="admin && notice" class="alarm" role="alert">{{ notice }}</p>
      <RouterView v-if="admin" />
      <section v-else class="panel pad offline">
        <h1>관리자 서비스에 연결하지 못했습니다</h1>
        <p role="status">{{ notice || '로그인 상태를 확인할 수 없습니다. 잠시 후 다시 시도해 주세요.' }}</p>
        <button type="button" :disabled="busy" @click="retry">{{ busy ? '확인 중…' : '다시 시도' }}</button>
      </section>
    </div>
    <LoginDialog v-if="expired" />
  </div>
</template>
