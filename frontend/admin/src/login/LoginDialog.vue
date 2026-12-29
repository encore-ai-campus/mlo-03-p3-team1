<script setup>
// 작업 중에 로그인이 만료되면 띄운다. 업무 화면은 AdminLayout이 가리고, 입력 중인 내용은 그대로 둔다.
import { onMounted, ref } from 'vue'
import { discard, expired } from '../shared/admin_api'
import LoginForm from './LoginForm.vue'

const dialog = ref()
onMounted(() => dialog.value.showModal())
// ESC를 여러 번 누르면 브라우저가 창을 닫을 수 있다. 다시 로그인하거나 내용을 버릴 때까지 다시 띄운다.
function reopen() { if (expired.value) dialog.value?.showModal() }
</script>

<template>
  <dialog ref="dialog" class="relogin" aria-labelledby="relogin-title" @cancel.prevent @close="reopen">
    <h2 id="relogin-title">다시 로그인해 주세요</h2>
    <p>로그인이 만료되었습니다. 같은 계정으로 로그인하면 입력 중인 내용이 그대로 다시 보입니다. 다른 계정으로 로그인하면 내용을 비웁니다.</p>
    <LoginForm/>
    <button type="button" class="later" @click="discard">작성 내용 버리고 나가기</button>
  </dialog>
</template>

<style scoped>
.relogin { width:min(400px, calc(100vw - 32px)); margin:auto; padding:26px; border:1px solid var(--line); border-radius:14px; color:inherit }
.relogin::backdrop { background:#10261a80 }
.relogin > p { margin:10px 0 18px; color:var(--muted); line-height:1.65 }
.later { width:100%; margin-top:10px }
</style>
