<script setup>
// 작업 중에 로그인이 만료되면 띄운다. 뒤의 화면과 입력 중인 내용은 그대로 둔다.
import { onMounted, ref } from 'vue'
import { expired } from '../shared/admin_api'
import LoginForm from './LoginForm.vue'

const dialog = ref()
onMounted(() => dialog.value.showModal())
</script>

<template>
  <dialog ref="dialog" class="relogin" aria-labelledby="relogin-title" @close="expired = false">
    <h2 id="relogin-title">다시 로그인해 주세요</h2>
    <p>로그인이 만료되었습니다. 입력 중인 내용은 그대로 있습니다. 로그인한 뒤 하던 작업을 한 번 더 눌러 주세요.</p>
    <LoginForm/>
    <button type="button" class="later" @click="dialog.close()">닫기</button>
  </dialog>
</template>

<style scoped>
.relogin { width:min(400px, calc(100vw - 32px)); margin:auto; padding:26px; border:1px solid var(--line); border-radius:14px; color:inherit }
.relogin::backdrop { background:#10261a80 }
.relogin > p { margin:10px 0 18px; color:var(--muted); line-height:1.65 }
.later { width:100%; margin-top:10px }
</style>
