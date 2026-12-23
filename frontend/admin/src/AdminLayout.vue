<script setup>
import { getFacility } from './shared/simulation'
import './admin.css'
</script>

<template>
  <div class="admin">
    <header>
      <div class="bar">
        <strong class="brand">
          <svg width="30" height="32" viewBox="0 0 30 32" aria-hidden="true">
            <path fill="#61e2c2" d="M15 0 29 8 15 16 1 8Z"/>
            <path fill="#5497ff" d="M1 11 14 19V32L1 24Z"/>
            <path fill="#deeaff" d="M29 11 16 19V32L29 24Z"/>
          </svg>OMNI
        </strong>
        <nav aria-label="관리자 메뉴">
          <RouterLink v-for="(label, name) in {network:'전국 물류 네트워크', analytics:'데이터 분석', orders:'주문 관리', inquiries:'문의 관리', products:'상품 등록'}"
            :key="name" :to="{ name, query: { facility: getFacility($route.query.facility)?.id } }"
            :class="{ 'router-link-active': $route.path.startsWith(`/admin/${name}`) }">
            {{ label }}
          </RouterLink>
        </nav>
        <span class="demo">시뮬레이션</span>
      </div>
    </header>
    <div class="workspace">
      <RouterView />
    </div>
  </div>
</template>
