<script setup>
import { onMounted, onUnmounted, ref } from 'vue'

const number = ref('')
let timer
let request
let stopped = false

async function refresh() {
  request = new AbortController()
  const timeout = setTimeout(() => request.abort(), 4000)
  try {
    const response = await fetch('/server_number.txt', {
      cache: 'no-store',
      signal: request.signal,
    })
    // server_number.txt 형식: "서버번호 IP뒷자리" (예: "1 125"). 홈 화면에는 서버 번호만 표시한다.
    const value = response.ok ? (await response.text()).trim().split(/\s+/)[0] : ''
    number.value = value === '1' || value === '2' ? value : '–'
  } catch {
    number.value = '–'
  } finally {
    clearTimeout(timeout)
    if (!stopped) timer = setTimeout(refresh, 2000)
  }
}

onMounted(refresh)
onUnmounted(() => {
  stopped = true
  clearTimeout(timer)
  request?.abort()
})
</script>

<template>
  <span>{{ number }}</span>
</template>
