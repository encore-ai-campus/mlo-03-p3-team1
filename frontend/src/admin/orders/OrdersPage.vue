<script setup>
import { ref } from 'vue'
import { advanceOrder, canAdvance, canResolve, claimStatuses, listOrders, orderTime, resolveClaim, stageLabel, stages } from './order_api'

// 관리자 인증 구현 전 임시 토큰. 새로고침하면 다시 입력한다.
const token = ref('')
const stage = ref('')
const claimStatus = ref('')
const orders = ref([])
const loaded = ref(false)
const busy = ref(false)
const message = ref('')

const money = n => n.toLocaleString('ko-KR') + '원'

async function load() {
  if (!token.value || busy.value) return
  busy.value = true
  message.value = ''
  try {
    orders.value = await listOrders(token.value, stage.value, claimStatus.value)
    loaded.value = true
  } catch (e) {
    message.value = e.message
  } finally { busy.value = false }
}

async function advance(order) {
  if (busy.value) return
  busy.value = true
  let notice = ''
  try {
    const result = await advanceOrder(token.value, order)
    notice = `주문 ${order.order_id}번을 '${stages[result.stage]}' 단계로 변경했습니다.`
  } catch (e) {
    notice = e.message
  } finally { busy.value = false }
  // 목록을 다시 불러온 뒤에 결과를 보여 준다. 조회 오류가 있으면 그 메시지가 우선한다.
  await load()
  if (!message.value) message.value = notice
}

async function resolve(order, decision) {
  if (busy.value) return
  busy.value = true
  let notice = ''
  try {
    const result = await resolveClaim(token.value, order, decision)
    notice = `주문 ${order.order_id}번 ${result.claim_type} 신청을 ${result.claim_status} 처리했습니다.`
      + (result.claim_type === '반품' && result.claim_status === '완료' ? ' 재고를 되돌리고 환불했습니다.' : '')
  } catch (e) {
    notice = e.message
  } finally { busy.value = false }
  await load()
  if (!message.value) message.value = notice
}
</script>

<template>
  <section class="panel">
    <div class="pad row">
      <div>
        <h1>주문 관리</h1>
        <small>주문은 접수 후 시간이 지나면 자동으로 진행되며, 여기서 한 단계씩 앞당길 수 있습니다.
          반품·교환 신청은 회수를 확인한 뒤 완료하거나 거절합니다. 반품 완료 시 재고를 되돌리고 환불합니다.</small>
      </div>
      <form class="row" @submit.prevent="load">
        <input v-model="token" type="password" autocomplete="off" aria-label="관리자 토큰" placeholder="관리자 토큰">
        <select v-model="stage" aria-label="주문 단계" @change="load">
          <option value="">전체 단계</option>
          <option v-for="(name, i) in stages" :key="i" :value="i">{{ name }}</option>
        </select>
        <select v-model="claimStatus" aria-label="클레임 처리 상태" @change="load">
          <option value="">전체 클레임</option>
          <option v-for="name in claimStatuses" :key="name" :value="name">클레임 {{ name }}</option>
        </select>
        <button :disabled="!token || busy">조회</button>
      </form>
    </div>
    <p v-if="message" class="pad hint" role="status">{{ message }}</p>
    <p v-else-if="!loaded" class="pad hint">
      관리자 토큰을 입력하고 <b>조회</b>를 누르면 주문 목록이 표시됩니다.
      토큰은 서버 <code>.env</code>의 <code>ADMIN_API_TOKEN</code> 값입니다.
    </p>
    <div v-if="loaded" class="scroll">
      <table>
        <thead>
          <tr><th>주문번호</th><th>접수 시각</th><th>회원</th><th>수령인</th><th>수량</th><th>금액</th><th>상태</th><th>변경</th></tr>
        </thead>
        <tbody>
          <tr v-for="order in orders" :key="order.order_id">
            <td>{{ order.order_id }}</td>
            <td>{{ orderTime(order.created_at) }}</td>
            <td>{{ order.email }}</td>
            <td>{{ order.recipient }}</td>
            <td>{{ order.item_count }}개</td>
            <td>{{ money(order.amount) }}</td>
            <td>{{ stageLabel(order) }}</td>
            <td>
              <button v-if="canAdvance(order)" :disabled="busy" @click="advance(order)">
                다음: {{ stages[order.stage + 1] }}
              </button>
              <span v-else-if="canResolve(order)" class="row">
                <button :disabled="busy" @click="resolve(order, '완료')">{{ order.claim_type }} 완료</button>
                <button :disabled="busy" @click="resolve(order, '거절')">거절</button>
              </span>
              <span v-else class="hint">-</span>
            </td>
          </tr>
          <tr v-if="!orders.length"><td colspan="8">조건에 맞는 주문이 없습니다.</td></tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
