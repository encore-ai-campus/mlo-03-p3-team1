<script setup>
import { reactive, ref } from 'vue'
import { adminToken as token } from '../shared/admin_api'
import { orderTime } from '../orders/order_api'
import {
  PAGE_SIZE, PUBLIC_ANSWER_NOTICE, answerFilters, answerInquiry, appendPage, getInquiry, inquiryLabel, listInquiries,
  syncDrafts, visibilityLabel,
} from './inquiry_api'

const answered = ref('false')
const inquiries = ref([])
// 문의별 입력 중인 답변과, 그 초안을 채울 때의 서버 답변. 목록을 다시 받아도 고친 초안은 지킨다.
const drafts = reactive({})
const pristine = reactive({})
// 저장이 충돌한 문의의 최신 서버 답변. 관리자가 비교한 뒤 다시 저장한다.
const conflicts = reactive({})
const hasMore = ref(false)
const loaded = ref(false)
const busy = ref(false)
const message = ref('')

function show(page, reset) {
  inquiries.value = reset ? page : appendPage(inquiries.value, page)
  hasMore.value = page.length === PAGE_SIZE
  syncDrafts(drafts, pristine, page)
  loaded.value = true
}

// 조회 버튼·필터 변경은 첫 페이지부터 다시 받는다.
async function load() {
  if (!token.value || busy.value) return
  busy.value = true
  message.value = ''
  try {
    show(await listInquiries(token.value, answered.value), true)
  } catch (e) {
    message.value = e.message
  } finally { busy.value = false }
}

async function more() {
  const last = inquiries.value.at(-1)
  if (!last || busy.value) return
  busy.value = true
  try {
    show(await listInquiries(token.value, answered.value, last.inquiry_id), false)
  } catch (e) {
    message.value = e.message
  } finally { busy.value = false }
}

function drop(inquiry) {
  inquiries.value = inquiries.value.filter(item => item.inquiry_id !== inquiry.inquiry_id)
}

async function save(inquiry) {
  const id = inquiry.inquiry_id
  const answer = (drafts[id] || '').trim()
  if (!answer || busy.value) return
  busy.value = true
  message.value = ''
  try {
    const result = await answerInquiry(token.value, inquiry, answer)
    inquiry.answered_at = result.answered_at
    message.value = `문의 ${id}번 답변을 ${inquiry.answer ? '수정' : '등록'}했습니다.`
    inquiry.answer = answer
    drafts[id] = pristine[id] = answer
    delete conflicts[id]
    // 답변 대기 목록에서는 답변한 문의를 뺀다. 다음 페이지는 문의번호 기준이라 누락되지 않는다.
    if (answered.value === 'false') drop(inquiry)
  } catch (e) {
    // 실패해도 입력한 답변은 그대로 둔다.
    message.value = e.message
    if (e.code === 'INQUIRY_NOT_FOUND') drop(inquiry)
    if (e.code === 'ANSWER_CHANGED') {
      try {
        const latest = await getInquiry(token.value, id)
        // 이후 저장은 최신 답변을 기준으로 비교한다. 초안은 관리자가 고른 내용을 유지한다.
        inquiry.answer = latest.answer
        pristine[id] = latest.answer ?? ''
        conflicts[id] = latest.answer ?? ''
        message.value = `문의 ${id}번은 다른 관리자가 먼저 답변을 바꿨습니다. 최신 답변과 비교한 뒤 다시 저장해 주세요.`
      } catch (reload) {
        message.value = reload.message
      }
    }
  } finally { busy.value = false }
}

function useLatest(inquiry) {
  const id = inquiry.inquiry_id
  drafts[id] = pristine[id] = conflicts[id]
  delete conflicts[id]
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
          <span class="visibility" :class="{ open: inquiry.is_public }">{{ visibilityLabel(inquiry) }}</span>
          <span class="hint">
            {{ inquiry.answer ? '답변 완료' : '답변 대기' }} · {{ inquiry.email }} · 문의 {{ orderTime(inquiry.created_at) }}
            <template v-if="inquiry.answered_at"> · 답변 {{ orderTime(inquiry.answered_at) }}</template>
          </span>
        </header>
        <p v-if="inquiry.product_name" class="hint">상품 · {{ inquiry.product_name }}</p>
        <p class="body">{{ inquiry.body }}</p>
        <div v-if="inquiry.inquiry_id in conflicts" class="conflict" role="alert">
          <b>다른 관리자가 저장한 최신 답변</b>
          <p>{{ conflicts[inquiry.inquiry_id] || '(답변 없음)' }}</p>
          <button type="button" :disabled="busy" @click="useLatest(inquiry)">최신 답변으로 바꾸기</button>
        </div>
        <p v-if="inquiry.is_public" class="publicNotice" role="note">{{ PUBLIC_ANSWER_NOTICE }}</p>
        <form @submit.prevent="save(inquiry)">
          <textarea v-model="drafts[inquiry.inquiry_id]" maxlength="2000" rows="3"
            :aria-label="`문의 ${inquiry.inquiry_id}번 답변`" placeholder="답변을 입력하세요."></textarea>
          <button :disabled="busy || !(drafts[inquiry.inquiry_id] || '').trim()
            || (drafts[inquiry.inquiry_id] || '').trim() === inquiry.answer">
            {{ inquiry.inquiry_id in conflicts ? '내 답변으로 다시 저장' : inquiry.answer ? '답변 수정' : '답변 등록' }}
          </button>
        </form>
      </article>
      <p v-if="!inquiries.length && !hasMore" class="pad hint">조건에 맞는 문의가 없습니다.</p>
      <div v-if="hasMore" class="pad">
        <button :disabled="busy" @click="more">문의 더 보기 · {{ inquiries.length }}건 표시 중</button>
      </div>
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
.inquiry .conflict { margin:0 0 10px; padding:10px 12px; border:1px solid #f0b4b4; background:#fff6f6; border-radius:8px }
.inquiry .conflict p { margin:6px 0; white-space:pre-wrap }
.inquiry .visibility { padding:2px 8px; border:1px solid var(--line); border-radius:999px; font-size:12px }
.inquiry .visibility.open { border-color:#d97706; color:#b45309; background:#fff7ed; font-weight:600 }
.inquiry .publicNotice { margin:0 0 8px; padding:8px 12px; border-radius:8px; background:#fff7ed; color:#9a3412; font-weight:600 }
</style>
