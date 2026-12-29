<script setup>
// 작업 중에 로그인이 만료되면 띄운다.
import { discard } from '../shared/admin_api'
import LockDialog from './LockDialog.vue'
import LoginForm from './LoginForm.vue'
</script>

<template>
  <LockDialog class="relogin" heading="다시 로그인해 주세요">
    <p>로그인이 만료되었습니다. 같은 계정으로 로그인하면 입력 중인 내용이 그대로 다시 보입니다. 다른 계정으로 로그인하면 내용을 비웁니다.</p>
    <LoginForm/>
    <button type="button" class="later" @click="discard">작성 내용 버리고 나가기</button>
  </LockDialog>
</template>
