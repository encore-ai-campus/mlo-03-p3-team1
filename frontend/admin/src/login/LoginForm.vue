<script setup>
import { ref } from 'vue'
import { login } from '../shared/admin_api'

const emit = defineEmits(['done'])
const email = ref('')
const password = ref('')
const busy = ref(false)
const error = ref('')

async function submit() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await login(email.value.trim(), password.value)
    emit('done')
  } catch (e) {
    error.value = e.status || e.incomplete ? e.message : '서버에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.'
  } finally {
    password.value = ''
    busy.value = false
  }
}
</script>

<template>
  <form class="login" @submit.prevent="submit">
    <label>이메일
      <input v-model="email" type="email" name="email" autocomplete="username" required maxlength="254" autofocus>
    </label>
    <label>비밀번호
      <input v-model="password" type="password" name="password" autocomplete="current-password" required maxlength="128">
    </label>
    <p v-if="error" role="alert">{{ error }}</p>
    <button class="action" :disabled="busy">{{ busy ? '확인 중…' : '로그인' }}</button>
  </form>
</template>

<style scoped>
.login { display:grid; gap:16px }
.login label { display:grid; gap:7px; font-weight:600 }
.login input { height:44px; font-weight:400 }
.login input:focus-visible { outline:2px solid var(--blue); outline-offset:1px }
.login .action { padding:12px }
.login .action:hover { background:#195015 }
.login .action:disabled { opacity:.55; cursor:default }
.login p { margin:0; color:#b03222; line-height:1.6 }
</style>
