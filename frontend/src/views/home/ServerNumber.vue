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
    const value = response.ok ? (await response.text()).trim() : ''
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
  <h1>{{ number }}</h1>
</template>
