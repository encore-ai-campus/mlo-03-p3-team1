import { createRouter, createWebHistory } from 'vue-router'
import { admin, checkSession, returnPath } from '../shared/admin_api'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: { name: 'network' } },
    { path: '/server', component: () => import('../views/home/ServerNumber.vue') },
    { path: '/admin/login', name: 'login', component: () => import('../login/LoginPage.vue') },
    {
      path: '/admin',
      component: () => import('../AdminLayout.vue'),
      children: [
        { path: '', redirect: { name: 'network' } },
        {
          path: 'network/:ledger(movements|stock)?', name: 'network',
          component: () => import('../network/NetworkPage.vue'),
        },
        {
          path: 'store-simulations', name: 'store-simulations',
          component: () => import('../network/StoreSimulationsPage.vue'),
        },
        {
          // 주문 단계 수동 변경.
          path: 'orders', name: 'orders',
          component: () => import('../orders/OrdersPage.vue'),
        },
        {
          // 1:1 문의·상품 Q&A 답변.
          path: 'inquiries', name: 'inquiries',
          component: () => import('../inquiries/InquiriesPage.vue'),
        },
        {
          path: 'products', name: 'products',
          component: () => import('../products/ProductRegistration.vue'),
        },
        {
          // 데이터 분석 하위 탭: 분석 요약, 지도 연동 관제, 운영 계획 그리드
          path: 'analytics',
          component: () => import('../analytics/AnalyticsLayout.vue'),
          children: [
            { path: '', name: 'analytics', component: () => import('../analytics/AnalyticsPage.vue') },
            { path: 'monitor', name: 'analytics-monitor', component: () => import('../analytics/MonitorPage.vue') },
            { path: 'plan', name: 'analytics-plan', component: () => import('../analytics/PlanPage.vue') },
          ],
        },
      ],
    },
  ],
})

// 화면을 열기 전에 로그인을 확인한다. 화면을 막는 것은 안내용이고, 실제 접근 제한은 서버가 한다.
router.beforeEach(async to => {
  if (!to.matched[0]?.path.startsWith('/admin')) return
  let loggedIn = Boolean(admin.value)
  if (!loggedIn) {
    try {
      loggedIn = await checkSession()
    } catch {
      return // 로그인 여부를 알 수 없다. AdminLayout이 다시 시도 안내를 보여 준다.
    }
  }
  if (to.name === 'login') return loggedIn ? returnPath(to.query.next) : undefined
  if (!loggedIn) return { name: 'login', query: { next: to.fullPath }, replace: true }
})

export default router
