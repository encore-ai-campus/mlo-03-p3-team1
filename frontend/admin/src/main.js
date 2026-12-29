import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import { watchSession } from './shared/admin_api'
import './assets/styles/reset.css'
import './assets/styles/main.css'

// 로그아웃한 뒤 브라우저의 뒤로 가기로 이전 화면이 그대로 복원되지 않게 한다.
addEventListener('pageshow', event => { if (event.persisted) location.reload() })

watchSession()
createApp(App).use(router).mount('#app')
