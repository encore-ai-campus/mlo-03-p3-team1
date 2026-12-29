<script setup>
import { useRoute, useRouter } from 'vue-router'
import { returnPath } from '../shared/admin_api'
import BrandMark from '../BrandMark.vue'
import LoginForm from './LoginForm.vue'
import '../admin.css'

const route = useRoute()
const router = useRouter()
</script>

<template>
  <div class="admin gate">
    <section class="panel">
      <strong class="brand"><BrandMark/>OMNI</strong>
      <h1>관리자 로그인</h1>
      <LoginForm @done="router.replace(returnPath(route.query.next))"/>
      <p class="hint">계정이 없거나 비밀번호를 잊었다면 서버 담당자에게 요청해 주세요.</p>
    </section>
  </div>
</template>

<style scoped>
.gate { min-height:100vh; display:grid; place-items:center; padding:24px 16px; background:#f6faf4 }
.gate .panel { width:100%; max-width:400px; padding:32px 28px }
.gate .brand { margin:0 }
.gate h1 { margin:22px 0 20px }
.gate .hint { margin:18px 0 0; line-height:1.6 }
</style>
