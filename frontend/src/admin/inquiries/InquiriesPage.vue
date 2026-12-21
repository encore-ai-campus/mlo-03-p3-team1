<script setup>
import { reactive, ref } from 'vue'
import { adminToken as token } from '../shared/admin_api'
import { orderTime } from '../orders/order_api'
import { answerFilters, answerInquiry, inquiryLabel, listInquiries } from './inquiry_api'

const answered = ref('false')
const inquiries = ref([])
const drafts = reactive({})
const loaded = ref(false)
const busy = ref(false)
const message = ref('')

async function load() {
  if (!token.value || busy.value) return
  busy.value = true
  message.value = ''
  try {
    inquiries.value = await listInquiries(token.value, answered.value)
    for (const key of Object.keys(drafts)) delete drafts[key]
    for (const inquiry of inquiries.value) drafts[inquiry.inquiry_id] = inquiry.answer ?? ''
    loaded.value = true
  } catch (e) {
    message.value = e.message
  } finally { busy.value = false }
}

async function save(inquiry) {
  const answer = (drafts[inquiry.inquiry_id] || '').trim()
  if (!answer || busy.value) return
  busy.value = true
  let notice = ''
  try {
    await answerInquiry(token.value, inquiry, answer)
    notice = `문의 ${inquiry.inquiry_id}번 답변을 ${inquiry.answer ? '수정' : '등록'}했습니다.`
  } catch (e) {
    notice = e.message
  } finally { busy.value = false }
  // 목록을 다시 불러온 뒤에 결과를 보여 준다. 조회 오류가 있으면 그 메시지가 우선한다.
  await load()
  if (!message.value) message.value = notice
}
</script>

<template>
  <section class="panel">
    <div class="pad row">
      <div>
        <h1>문의 관리</h1>
        <small>회원의 1:1 문의와 상품 Q&amp;A에 답변합니다. 저장한 답변은 회원 마이페이지에 바로 표시됩니다.</small>
      </div>
      <form class="row" @submit.prevent="load">
        <input v-model="token" type="password" autocomplete="off" aria-label="관리자 토큰" placeholder="관리자 토큰">
        <select v-model="answered" aria-label="답변 상태" @change="load">
          <option v-for="[value, label] in answerFilters" :key="value" :value="value">{{ label }}</option>
        </select>
        <button :disabled="!token || busy">조회</button>
      </form>
    </div>
    <p v-if="message" class="pad hint" role="status">{{ message }}</p>
    <p v-else-if="!loaded" class="pad hint">
      관리자 토큰을 입력하고 <b>조회</b>를 누르면 문의 목록이 표시됩니다.
      토큰은 서버 <code>.env</code>의 <code>ADMIN_API_TOKEN</code> 값입니다.
    </p>
    <div v-if="loaded" class="inquiries">
      <article v-for="inquiry in inquiries" :key="inquiry.inquiry_id" class="inquiry">
        <header class="row">
          <strong>{{ inquiryLabel(inquiry) }}</strong>
          <span class="hint">
            {{ inquiry.answer ? '답변 완료' : '답변 대기' }} · {{ inquiry.email }} · {{ orderTime(inquiry.created_at) }}
          </span>
        </header>
        <p v-if="inquiry.product_name" class="hint">상품 · {{ inquiry.product_name }}</p>
        <p class="body">{{ inquiry.body }}</p>
        <form @submit.prevent="save(inquiry)">
          <textarea v-model="drafts[inquiry.inquiry_id]" maxlength="2000" rows="3"
            :aria-label="`문의 ${inquiry.inquiry_id}번 답변`" placeholder="답변을 입력하세요."></textarea>
          <button :disabled="busy || !(drafts[inquiry.inquiry_id] || '').trim()
            || (drafts[inquiry.inquiry_id] || '').trim() === inquiry.answer">
            {{ inquiry.answer ? '답변 수정' : '답변 등록' }}
          </button>
        </form>
      </article>
      <p v-if="!inquiries.length" class="pad hint">조건에 맞는 문의가 없습니다.</p>
    </div>
  </section>
</template>

<style scoped>
.inquiries { border-top:1px solid var(--line) }
.inquiry { padding:16px 20px; border-bottom:1px solid var(--line) }
.inquiry header { gap:12px; flex-wrap:wrap }
.inquiry .body { margin:10px 0; white-space:pre-wrap }
.inquiry form { display:flex; gap:10px; align-items:flex-end }
.inquiry textarea { flex:1; min-height:64px; padding:8px 10px; border:1px solid var(--line); border-radius:8px; font:inherit; resize:vertical }
</style>
