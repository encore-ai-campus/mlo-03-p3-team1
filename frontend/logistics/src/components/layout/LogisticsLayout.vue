<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppIcon from '../common/AppIcon.vue'
import BrandLockup from '../common/BrandLockup.vue'
import ServerNumber from '../../views/home/ServerNumber.vue'
import { logistics, productName, setDemoSession } from '../../stores/logistics.js'
import { sections } from '../../views/logistics/sections.js'

const router = useRouter()
const route = useRoute()
const menuOpen = ref(false)
const search = ref('')
const searchOpen = ref(false)
const nav = [['dashboard', { label: '대시보드', icon: 'dashboard' }], ...Object.entries(sections)]
const currentLabel = computed(() => sections[route.name]?.title ?? '대시보드')
const matches = computed(() => {
  const term = search.value.trim().toLowerCase()
  if (!term) return []
  return Object.keys(sections).flatMap((section) => logistics[section].map((record) => ({
    section, id: record.id, title: record.name ?? (record.sku ? productName(record.sku) : record.orderId ?? record.id),
    keywords: [record.tracking, record.brand, record.lot, record.location, record.orderId, record.sku],
  }))).filter(({ id, title, keywords }) => [id, title, ...keywords].some((item) => item?.toLowerCase().includes(term))).slice(0, 8)
})

function openMatch(match) {
  if (!match) return
  router.push({ name: match.section, query: { record: match.id } })
  searchOpen.value = false
  search.value = ''
}

function logout() {
  setDemoSession(false)
  router.replace({ name: 'login' })
}
</script>

<template>
  <div class="shell">
    <aside class="sidebar" :class="{ 'sidebar-open': menuOpen }">
      <RouterLink :to="{ name: 'dashboard' }" class="brand-link" aria-label="OMNI Logistics 대시보드" @click="menuOpen = false">
        <BrandLockup />
      </RouterLink>

      <div class="side-profile">
        <span class="avatar" aria-hidden="true">OM</span>
        <div><strong>물류 운영팀</strong><small>관리자 워크스페이스</small></div>
      </div>
      <nav aria-label="물류 업무" class="main-nav">
        <p>물류 운영</p>
        <RouterLink v-for="[name, item] in nav" :key="name" :to="{ name }" @click="menuOpen = false">
          <AppIcon :name="item.icon" />{{ item.label }}
        </RouterLink>
      </nav>
      <div class="sidebar-bottom">
        <div class="demo-label"><span></span>데모 워크스페이스</div>
        <button class="sign-out" type="button" @click="logout"><AppIcon name="logout" />로그아웃</button>
      </div>
    </aside>
    <button v-if="menuOpen" class="mobile-overlay" type="button" aria-label="메뉴 닫기" @click="menuOpen = false"></button>

    <div class="workspace">
      <header class="topbar">
        <button type="button" class="icon-button mobile-menu" aria-label="메뉴 열기" :aria-expanded="menuOpen" @click="menuOpen = !menuOpen"><AppIcon name="menu" /></button>
        <div class="breadcrumbs"><span>물류 운영</span><AppIcon name="chevron" /><strong>{{ currentLabel }}</strong></div>
        <form class="global-search" role="search" @submit.prevent="openMatch(matches[0])" @focusout="(event) => { if (!event.currentTarget.contains(event.relatedTarget)) searchOpen = false }">
          <label><AppIcon name="search" /><input v-model="search" aria-label="전체 업무 검색" placeholder="상품, 주문, 송장 검색" @focus="searchOpen = true" @input="searchOpen = true" @keydown.esc="searchOpen = false" /></label>
          <div v-if="searchOpen && search.trim()" class="search-results">
            <button v-for="match in matches" :key="`${match.section}-${match.id}`" type="button" @click="openMatch(match)">
              <span>{{ match.title }}<small>{{ match.id }}</small></span><small>{{ sections[match.section].label }}</small>
            </button>
            <p v-if="!matches.length">검색 결과가 없습니다.</p>
          </div>
        </form>
        <span class="top-avatar" title="데모 관리자">OM</span>
      </header>
      <main id="main-content" class="workspace-content">
        <RouterView v-slot="{ Component }"><component :is="Component" :key="route.name" /></RouterView>
      </main>
      <footer class="workspace-footer"><span>OMNI Logistics</span><span class="server-marker">배포 서버 <ServerNumber /></span></footer>
    </div>
  </div>
</template>
