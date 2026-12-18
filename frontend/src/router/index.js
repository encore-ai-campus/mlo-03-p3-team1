import Home from '../views/home/ServerNumber.vue'
import { createRouter, createWebHistory } from 'vue-router'

export default createRouter({
  history: createWebHistory(),
  routes: [{ path: '/', name: 'home', component: Home }],
})
