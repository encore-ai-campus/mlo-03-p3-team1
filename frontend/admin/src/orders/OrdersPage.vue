<script setup>
import { onMounted, ref } from 'vue'
import { advanceOrder, canAdvance, canResolve, claimStatuses, listOrders, movesByShipment, orderTime, resolveClaim, shipmentLabel, stageLabel, stages } from './order_api'

const stage = ref('')
const claimStatus = ref('')
const orders = ref([])
const loaded = ref(false)
const busy = ref(false)
const message = ref('')

const money = n => n.toLocaleString('ko-KR') + '원'

// 상태 배지 색: 진행 중 주문은 단계별, 클레임은 처리 상태별로 구분한다.
function tone(order) {
  if (order.claim_type === '취소') return 'void'
  if (order.claim_type) return (order.claim_status || '신청') === '신청' ? 'claim' : order.claim_status === '완료' ? 'settled' : 'void'
  return ['new', 'prep', 'ship', 'done'][order.stage] ?? 'void'
}

async function load() {
  if (busy.value) return
  busy.value = true
  message.value = ''
  try {
    orders.value = await listOrders(stage.value, claimStatus.value)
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
    const result = await advanceOrder(order)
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
    const result = await resolveClaim(order, decision)
    notice = `주문 ${order.order_id}번 ${result.claim_type} 신청을 ${result.claim_status} 처리했습니다.`
      + (result.claim_type === '반품' && result.claim_status === '완료' ? ' 재고를 되돌리고 환불했습니다.' : '')
  } catch (e) {
    notice = e.message
  } finally { busy.value = false }
  await load()
  if (!message.value) message.value = notice
}

onMounted(load)
</script>

<template>
  <section class="panel orders">
    <header class="head">
      <div class="intro">
        <h1>주문 관리</h1>
        <p>주문은 접수 후 시간이 지나면 자동으로 진행되며, 여기서 한 단계씩 앞당길 수 있습니다.
          출고 작업이 있는 주문은 피킹·포장·출고 작업에 따라 단계가 바뀝니다.
          반품·교환 신청은 회수를 확인한 뒤 완료하거나 거절합니다. 반품 완료 시 재고를 되돌리고 환불합니다.</p>
      </div>
      <form class="toolbar" @submit.prevent="load">
        <select v-model="stage" :disabled="busy" aria-label="주문 단계" @change="load">
          <option value="">전체 단계</option>
          <option v-for="(name, i) in stages" :key="i" :value="i">{{ name }}</option>
        </select>
        <select v-model="claimStatus" :disabled="busy" aria-label="클레임 처리 상태" @change="load">
          <option value="">전체 클레임</option>
          <option v-for="name in claimStatuses" :key="name" :value="name">클레임 {{ name }}</option>
        </select>
        <button class="primary" :disabled="busy">조회</button>
      </form>
    </header>
    <p v-if="message" class="notice" role="status">{{ message }}</p>
    <p v-else-if="!loaded" class="empty">주문을 불러오는 중입니다.</p>
    <div v-if="loaded" class="scroll">
      <table>
        <thead>
          <tr><th>주문번호</th><th>접수 시각</th><th>회원</th><th>수령인</th><th>출고 센터</th><th>수량</th><th>금액</th><th>상태</th><th>변경</th></tr>
        </thead>
        <tbody>
          <tr v-for="order in orders" :key="order.order_id">
            <td class="id">{{ order.order_id }}</td>
            <td class="soft">{{ orderTime(order.created_at) }}</td>
            <td class="soft">{{ order.email }}</td>
            <td>{{ order.recipient }}</td>
            <td>{{ order.fulfillment_center_name || order.fulfillment_center_id || '-' }}</td>
            <td>{{ order.item_count }}개</td>
            <td class="amount">{{ money(order.amount) }}</td>
            <td class="state">
              <span class="badge" :data-tone="tone(order)">{{ stageLabel(order) }}</span>
              <span v-if="!order.claim_type" class="track" aria-hidden="true">
                <i v-for="(name, i) in stages" :key="name" :class="{ on: i <= order.stage }"></i>
              </span>
              <span v-if="order.shipment_status" class="shipment">출고 작업: {{ shipmentLabel(order) }}</span>
            </td>
            <td class="change">
              <button v-if="canAdvance(order)" class="next" :disabled="busy" @click="advance(order)">
                다음: {{ stages[order.stage + 1] }}
              </button>
              <template v-else-if="movesByShipment(order)">
                <button class="next" disabled :aria-describedby="`shipment-note-${order.order_id}`">
                  다음: {{ stages[order.stage + 1] }}
                </button>
                <span :id="`shipment-note-${order.order_id}`" class="shipment">출고 작업으로 진행</span>
              </template>
              <span v-else-if="canResolve(order)" class="pair">
                <button class="accept" :disabled="busy" @click="resolve(order, '완료')">{{ order.claim_type }} 완료</button>
                <button class="reject" :disabled="busy" @click="resolve(order, '거절')">거절</button>
              </span>
              <span v-else class="soft">-</span>
            </td>
          </tr>
          <tr v-if="!orders.length"><td colspan="8" class="none">조건에 맞는 주문이 없습니다.</td></tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<style scoped>
.orders {
  --leaf:#246a1c; --lime:#50DF00; --mint:#f1fbeb; --mint-line:#d6efc9;
  border-color:#e3eddf;
}
.head { display:flex; flex-wrap:wrap; gap:18px 32px; align-items:flex-end; justify-content:space-between;
  padding:26px 28px 22px; background:linear-gradient(180deg, var(--mint), white) }
.intro { flex:1 1 360px; max-width:68ch }
.intro h1 { margin:0 0 6px }
.intro p { margin:0; color:var(--muted); font-size:13px; line-height:1.65 }
.toolbar { display:flex; flex-wrap:wrap; gap:8px; align-items:center }
.orders :is(input,select,button) { border-color:#d5e2d0; transition:border-color .15s, box-shadow .15s, background .15s }
.orders :is(input,select,button):focus-visible { outline:none; border-color:var(--lime); box-shadow:0 0 0 3px #50df0033 }
.orders button:disabled { opacity:.45; cursor:not-allowed }
.orders .primary { background:var(--leaf); border-color:var(--leaf); color:white; font-weight:600; padding-inline:18px }
.orders .primary:hover:not(:disabled) { background:#1c5615 }
.notice { margin:0; padding:12px 28px; background:#f4fbef; border-block:1px solid var(--mint-line); color:#24552a; font-weight:600; font-size:13px }
.empty { margin:0; padding:28px; color:var(--muted); font-size:13px; border-top:1px solid #edf2ea }

.orders table { text-align:left }
.orders th { background:#fafcf8; color:#6a7c70; font-weight:600; font-size:12px; padding-block:11px; border-top:1px solid #edf2ea }
.orders td { border-top:1px solid #eef2ec; padding-block:14px }
.orders tbody tr { transition:background .12s }
.orders tbody tr:hover { background:#fbfef9 }
.orders th:nth-child(5), .orders th:nth-child(6), .orders td:nth-child(5), .orders .amount { text-align:right }
.id { font-weight:700; color:#183921 }
.soft { color:var(--muted) }
.amount { font-weight:600; color:#183921 }

.state { min-width:150px }
.badge { display:inline-block; padding:3px 10px; border-radius:999px; font-size:12px; font-weight:600;
  background:#f1f4f2; color:#5b6b61 }
.badge[data-tone="new"] { background:#fff5dc; color:#8f5a00 }
.badge[data-tone="prep"] { background:#eef0ff; color:#4a4fc2 }
.badge[data-tone="ship"] { background:#e6f2ff; color:#1f63c4 }
.badge[data-tone="done"] { background:#e6f8dc; color:#22661a }
.badge[data-tone="claim"] { background:#ffe9e9; color:#c23b44 }
.badge[data-tone="settled"] { background:#eef5ec; color:#3f6a3a }
.track { display:flex; gap:3px; width:96px; margin-top:7px }
.track i { flex:1; height:4px; border-radius:2px; background:#e6ece4 }
.track i.on { background:var(--lime) }

.shipment { display:block; margin-top:6px; color:var(--muted); font-size:12px; white-space:nowrap }

.change { width:1%; }
.pair { display:inline-flex; gap:6px }
.orders .next { border-color:var(--mint-line); background:var(--mint); color:var(--leaf); font-weight:600 }
.orders .next:hover:not(:disabled) { background:#e2f7d6 }
.orders .accept { border-color:#ffc9c9; background:#fff1f1; color:#b8343e; font-weight:600 }
.orders .accept:hover:not(:disabled) { background:#ffe4e4 }
.orders .reject { color:#5b6b61 }
.orders .reject:hover:not(:disabled) { background:#f3f5f3 }
.orders td.none { padding:36px 18px; text-align:center; color:var(--muted) }

@media(max-width:600px){
  .head { padding:20px 16px 18px }
  .notice, .empty { padding-inline:16px }
  .toolbar { width:100% }
}
@media(prefers-reduced-motion:reduce){ .orders * { transition:none !important } }
</style>
