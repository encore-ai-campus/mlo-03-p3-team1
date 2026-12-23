import { createRouter, createWebHistory } from 'vue-router'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: { name: 'network' } },
    { path: '/server', component: () => import('../views/home/ServerNumber.vue') },
    {
      path: '/admin',
      // 현재는 공개 시뮬레이션이며 실제 관리자 데이터 연동 시 권한 검증이 필요하다.
      component: () => import('../AdminLayout.vue'),
      children: [
        { path: '', redirect: { name: 'network' } },
        {
          path: 'network/:ledger(movements|stock)?', name: 'network',
          component: () => import('../network/NetworkPage.vue'),
        },
        {
          // 주문 단계 수동 변경. API는 관리자 토큰으로 보호된다.
          path: 'orders', name: 'orders',
          component: () => import('../orders/OrdersPage.vue'),
        },
        {
          // 1:1 문의·상품 Q&A 답변. API는 관리자 토큰으로 보호된다.
          path: 'inquiries', name: 'inquiries',
          component: () => import('../inquiries/InquiriesPage.vue'),
        },
        {
          path: 'products', name: 'products',
          component: () => import('../products/ProductRegistration.vue'),
          beforeEnter: async () => {
            const { authorize } = await import('../products/product_api')
            await authorize()
          },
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
