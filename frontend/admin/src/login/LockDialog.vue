<script setup>
// 업무 화면을 가린 동안 띄우는 창. 화면은 AdminLayout이 가리고, 입력 중인 내용은 그대로 둔다.
import { onMounted, ref } from 'vue'
import { locked } from '../shared/admin_api'

defineProps({ heading: { type: String, required: true } })
const dialog = ref()
onMounted(() => dialog.value.showModal())
// ESC를 여러 번 누르면 브라우저가 창을 닫을 수 있다. 확인이 끝날 때까지 다시 띄운다.
function reopen() { if (locked.value) dialog.value?.showModal() }
</script>

<template>
  <dialog ref="dialog" class="lock" aria-labelledby="lock-title" @cancel.prevent @close="reopen">
    <h2 id="lock-title">{{ heading }}</h2>
    <slot/>
  </dialog>
</template>

<style scoped>
.lock { width:min(400px, calc(100vw - 32px)); margin:auto; padding:26px; border:1px solid var(--line); border-radius:14px; color:inherit }
.lock::backdrop { background:#10261a80 }
.lock > :slotted(p) { margin:10px 0 18px; color:var(--muted); line-height:1.65 }
.lock > :slotted(.later) { width:100%; margin-top:10px }
.lock > :slotted(.action) { width:100% }
</style>
