<script setup>
// 만료된 것이 아니라 서버에 연결하지 못해 누가 로그인해 있는지 확인할 수 없을 때 띄운다.
import { ref } from 'vue'
import { checkNow } from '../shared/admin_api'
import LockDialog from './LockDialog.vue'

const busy = ref(false)
async function retry() {
  busy.value = true
  await checkNow()
  busy.value = false
}
</script>

<template>
  <LockDialog class="verify" heading="로그인 상태를 확인하지 못했습니다">
    <p role="status">서버에 연결되면 화면이 다시 열립니다. 입력 중인 내용은 그대로 있고, 확인될 때까지 저장하지 않습니다.</p>
    <button type="button" class="action" :disabled="busy" @click="retry">{{ busy ? '확인 중…' : '다시 시도' }}</button>
  </LockDialog>
</template>
