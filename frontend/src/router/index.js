import { createRouter, createWebHistory } from 'vue-router'

// 별도 빌드에서는 상대 앱의 라우트와 청크를 제외한다. 기본 개발 환경은 둘 다 제공한다.
export default createRouter({
  history: createWebHistory(),
  routes: [
    ...(import.meta.env.MODE === 'admin'
      ? [{ path: '/', redirect: { name: 'network' } }]
      : [
        { path: '/', name: 'home', component: () => import('../stores/views/StoreFront.vue') },
        {
          path: '/page=:parameters',
          redirect: to => ({
            name: 'home',
            query: {...Object.fromEntries(new URLSearchParams(to.path.slice(1))), ...to.query},
            hash: to.hash,
          }),
        },
      ]),
    { path: '/server', component: () => import('../views/home/ServerNumber.vue') },
    ...(import.meta.env.MODE === 'user' ? [] : [{
      path: '/admin',
      // 현재는 공개 시뮬레이션이며 실제 관리자 데이터 연동 시 권한 검증이 필요하다.
      component: () => import('../admin/AdminLayout.vue'),
      children: [
        { path: '', redirect: { name: 'network' } },
        {
          path: 'network/:ledger(movements|stock)?', name: 'network',
          component: () => import('../admin/network/NetworkPage.vue'),
        },
        {
          // 주문 단계 수동 변경. API는 관리자 토큰으로 보호된다.
          path: 'orders', name: 'orders',
          component: () => import('../admin/orders/OrdersPage.vue'),
        },
        {
          // 1:1 문의·상품 Q&A 답변. API는 관리자 토큰으로 보호된다.
          path: 'inquiries', name: 'inquiries',
          component: () => import('../admin/inquiries/InquiriesPage.vue'),
        },
        {
          // 데이터 분석 하위 탭: 분석 요약, 지도 연동 관제, 운영 계획 그리드
          path: 'analytics',
          component: () => import('../admin/analytics/AnalyticsLayout.vue'),
          children: [
            { path: '', name: 'analytics', component: () => import('../admin/analytics/AnalyticsPage.vue') },
            { path: 'monitor', name: 'analytics-monitor', component: () => import('../admin/analytics/MonitorPage.vue') },
            { path: 'plan', name: 'analytics-plan', component: () => import('../admin/analytics/PlanPage.vue') },
          ],
        },
      ],
    }]),
  ],
})
