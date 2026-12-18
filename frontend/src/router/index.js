import Home from '../views/home/BeautyShop.vue'
import { createRouter, createWebHistory } from 'vue-router'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: Home },
    { path: '/server', component: () => import('../views/home/ServerNumber.vue') },
    {
      path: '/admin',
      // 관리자 권한 API가 준비되기 전에는 개발 서버에서만 시뮬레이션을 제공한다.
      beforeEnter: () => import.meta.env.DEV || { name: 'home' },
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
