<script setup>
import { useRoute, useRouter } from 'vue-router'
import AppIcon from '../../components/common/AppIcon.vue'
import BrandLockup from '../../components/common/BrandLockup.vue'
import { setDemoSession } from '../../stores/logistics.js'

const route = useRoute()
const router = useRouter()

function enterDemo() {
  setDemoSession(true)
  const next = typeof route.query.next === 'string' ? router.resolve(route.query.next) : null
  router.replace(next?.name && next.name !== 'login' ? next : { name: 'dashboard' })
}
</script>

<template>
  <main class="login-page">
    <section class="card login-card" aria-labelledby="login-title">
      <BrandLockup />
      <h1 id="login-title">물류 운영 워크스페이스</h1>
      <p>샘플 데이터로 상품, 입출고, 재고 및 배송 업무를 체험할 수 있습니다.</p>
      <button type="button" class="button primary" @click="enterDemo">데모 워크스페이스 열기<AppIcon name="arrow" /></button>
      <p class="login-note">관리자 계정 인증은 서버 연동이 필요합니다.</p>
    </section>
  </main>
</template>
