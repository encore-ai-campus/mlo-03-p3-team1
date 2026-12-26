<script setup>
import { ref } from 'vue'
import { signup } from '../services/signup'
import { validNewPassword } from '../services/password'

defineEmits(['home'])
const email = ref('')
const password = ref('')
const confirm = ref('')
const pending = ref(false)
const done = ref(false)
const error = ref('')

async function submit() {
  if (pending.value) return
  if (password.value !== confirm.value) {
    error.value = '비밀번호가 일치하지 않아요.'
    return
  }
  if (!validNewPassword(password.value)) {
    error.value = '비밀번호는 영문과 특수문자를 포함해 8~128자로 입력해 주세요.'
    return
  }
  pending.value = true
  error.value = ''
  try {
    error.value = await signup(email.value.trim(), password.value)
    done.value = !error.value
  } catch {
    error.value = '가입 서비스에 연결할 수 없어요. 잠시 후 다시 시도해 주세요.'
  } finally {
    password.value = confirm.value = ''
    pending.value = false
  }
}
</script>

<template>
  <section class="signup">
    <template v-if="done">
      <h3 role="status">회원가입이 완료됐어요.</h3>
      <button class="primary" @click="$emit('home')">로그인하기</button>
    </template>
    <form v-else @submit.prevent="submit">
      <label>이메일<input v-model="email" type="email" autocomplete="email" maxlength="254" placeholder="email@example.com" required /></label>
      <label>비밀번호<input v-model="password" type="password" autocomplete="new-password" minlength="8" maxlength="128" placeholder="영문·특수문자 포함 8~128자" required /></label>
      <label>비밀번호 확인<input v-model="confirm" type="password" autocomplete="new-password" maxlength="128" placeholder="비밀번호를 한 번 더 입력해 주세요" required /></label>
      <p v-if="error" role="alert">{{ error }}</p>
      <button class="primary" :disabled="pending">{{ pending ? '가입 중…' : '회원가입' }}</button>
    </form>
  </section>
</template>

<style scoped>
.signup { max-width: 420px; margin: 44px auto }
.signup [role=alert] { color: #b33136 }
</style>
