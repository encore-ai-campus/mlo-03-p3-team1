import { h } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'

const Home = { render: () => h('h1', '물류 관리') }

export default createRouter({
  history: createWebHistory(),
  routes: [{ path: '/', name: 'home', component: Home }],
})
