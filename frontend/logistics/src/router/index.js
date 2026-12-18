import { createRouter, createWebHashHistory } from 'vue-router'
import LogisticsLayout from '../components/layout/LogisticsLayout.vue'
import DashboardView from '../views/dashboard/DashboardView.vue'
import OperationsView from '../views/logistics/OperationsView.vue'
import LoginView from '../views/logistics/LoginView.vue'
import { demoSession } from '../stores/logistics.js'
import { sections } from '../views/logistics/sections.js'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/login', name: 'login', component: LoginView },
    {
      path: '/', component: LogisticsLayout, children: [
        { path: '', name: 'dashboard', component: DashboardView },
        ...Object.keys(sections).map((section) => ({
          path: section, name: section, component: OperationsView, props: { section },
        })),
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.beforeEach((to) => {
  if (to.name !== 'login' && !demoSession.active) {
    return { name: 'login', query: { next: to.path } }
  }
})

export default router
