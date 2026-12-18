<script setup>
import './dashboard.css'

const tabs = [
  { name: 'analytics', no: '01', label: '분석 요약' },
  { name: 'analytics-monitor', no: '02', label: '지도 연동 관제' },
  { name: 'analytics-plan', no: '03', label: '운영 계획 그리드' },
]
</script>

<template>
  <nav class="subtabs" aria-label="데이터 분석 화면">
    <RouterLink v-for="t in tabs" :key="t.name" exact-active-class="current"
      :to="{ name: t.name, query: t.name === 'analytics-plan' ? {} : { facility: $route.query.facility } }">
      <span>{{ t.no }}</span>{{ t.label }}
    </RouterLink>
  </nav>
  <RouterView />
</template>
