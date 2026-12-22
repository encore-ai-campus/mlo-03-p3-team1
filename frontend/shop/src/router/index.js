import { createRouter, createWebHistory } from 'vue-router'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: () => import('../views/StoreFront.vue') },
    {
      path: '/page=:parameters',
      redirect: to => ({ name: 'home', query: { ...Object.fromEntries(new URLSearchParams(to.path.slice(1))), ...to.query }, hash: to.hash }),
    },
    { path: '/server', component: () => import('../views/home/ServerNumber.vue') },
  ],
})
