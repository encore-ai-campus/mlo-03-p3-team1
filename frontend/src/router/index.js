import Home from '../stores/views/BeautyShop.vue'
import { createRouter, createWebHistory } from 'vue-router'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: Home },
    { path: '/server', component: () => import('../views/home/ServerNumber.vue') },
    {
      path: '/admin',
      // 현재는 공개 시뮬레이션이며 실제 관리자 데이터 연동 시 권한 검증이 필요하다.
      component: () => import('../admin/AdminLayout.vue'),
      children: [
        { path: '', redirect: { name: 'network' } },
        {
          path: 'network', name: 'network',
          component: () => import('../admin/network/NetworkPage.vue'),
        },
        {
          path: 'analytics', name: 'analytics',
          component: () => import('../admin/analytics/AnalyticsPage.vue'),
        },
      ],
    },
  ],
})
