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

function pick(value) {
  if (answered.value === value) return
  answered.value = value
  load()
}

function useLatest(inquiry) {
  const id = inquiry.inquiry_id
  drafts[id] = pristine[id] = conflicts[id]
  delete conflicts[id]
}
</script>

<template>
  <section class="panel inquiry-board">
    <header class="head">
      <div class="intro">
        <h1>문의 관리</h1>
        <p>회원의 1:1 문의와 상품 Q&amp;A에 답변합니다. 저장한 답변은 회원 마이페이지에 바로 표시됩니다.</p>
      </div>
      <form class="toolbar" @submit.prevent="load">
        <div class="segments" role="group" aria-label="답변 상태">
          <button v-for="[value, label] in answerFilters" :key="value" type="button"
            :aria-pressed="answered === value" @click="pick(value)">{{ label }}</button>
        </div>
        <input v-model="token" type="password" autocomplete="off" aria-label="관리자 토큰" placeholder="관리자 토큰">
        <button class="primary" :disabled="!token || busy">조회</button>
      </form>
    </header>
    <p v-if="message" class="notice" role="status">{{ message }}</p>
    <p v-else-if="!loaded" class="empty">
      관리자 토큰을 입력하고 <b>조회</b>를 누르면 문의 목록이 표시됩니다.
      토큰은 서버 <code>.env</code>의 <code>ADMIN_API_TOKEN</code> 값입니다.
    </p>
    <div v-if="loaded" class="inquiries">
      <article v-for="inquiry in inquiries" :key="inquiry.inquiry_id" class="inquiry"
        :data-state="inquiry.answer ? 'answered' : 'waiting'">
        <header>
          <div class="tags">
            <span class="answer-state">{{ inquiry.answer ? '답변 완료' : '답변 대기' }}</span>
            <span class="visibility" :class="{ open: inquiry.is_public }">{{ visibilityLabel(inquiry) }}</span>
            <span v-if="inquiry.product_name" class="product">{{ inquiry.product_name }}</span>
          </div>
          <h2>{{ inquiryLabel(inquiry) }}</h2>
          <p class="meta">
            <span>{{ inquiry.email }}</span>
            <span>문의 {{ orderTime(inquiry.created_at) }}</span>
            <span v-if="inquiry.answered_at">답변 {{ orderTime(inquiry.answered_at) }}</span>
          </p>
        </header>
        <p class="body">{{ inquiry.body }}</p>
        <div v-if="inquiry.inquiry_id in conflicts" class="conflict" role="alert">
          <b>다른 관리자가 저장한 최신 답변</b>
          <p>{{ conflicts[inquiry.inquiry_id] || '(답변 없음)' }}</p>
          <button type="button" :disabled="busy" @click="useLatest(inquiry)">최신 답변으로 바꾸기</button>
        </div>
        <p v-if="inquiry.is_public" class="publicNotice" role="note">{{ PUBLIC_ANSWER_NOTICE }}</p>
        <form class="reply" @submit.prevent="save(inquiry)">
          <textarea v-model="drafts[inquiry.inquiry_id]" maxlength="2000" rows="3"
            :aria-label="`문의 ${inquiry.inquiry_id}번 답변`" placeholder="답변을 입력하세요."></textarea>
          <button class="primary" :disabled="busy || !(drafts[inquiry.inquiry_id] || '').trim()
            || (drafts[inquiry.inquiry_id] || '').trim() === inquiry.answer">
            {{ inquiry.inquiry_id in conflicts ? '내 답변으로 다시 저장' : inquiry.answer ? '답변 수정' : '답변 등록' }}
          </button>
        </form>
      </article>
      <p v-if="!inquiries.length && !hasMore" class="empty">조건에 맞는 문의가 없습니다.</p>
      <div v-if="hasMore" class="more">
        <button :disabled="busy" @click="more">문의 더 보기 ({{ inquiries.length }}건 표시 중)</button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.inquiry-board {
  --leaf:#246a1c; --lime:#50DF00; --mint:#f1fbeb; --mint-line:#d6efc9;
  --sun:#fff4dd; --sun-ink:#8f5a00;
  border-color:#e3eddf;
}
.head { display:flex; flex-wrap:wrap; gap:18px 32px; align-items:flex-end; justify-content:space-between;
  padding:26px 28px 22px; background:linear-gradient(180deg, var(--mint), white) }
.intro { flex:1 1 360px; max-width:68ch }
.intro h1 { margin:0 0 6px }
.intro p { margin:0; color:var(--muted); font-size:13px; line-height:1.65 }
.toolbar { display:flex; flex-wrap:wrap; gap:8px; align-items:center }
.toolbar input { width:160px }
.inquiry-board :is(input,select,button,textarea) { border-color:#d5e2d0; transition:border-color .15s, box-shadow .15s, background .15s }
.inquiry-board :is(input,select,button,textarea):focus-visible { outline:none; border-color:var(--lime); box-shadow:0 0 0 3px #50df0033 }
.inquiry-board button:disabled { opacity:.45; cursor:not-allowed }
.inquiry-board .primary { background:var(--leaf); border-color:var(--leaf); color:white; font-weight:600; padding-inline:18px }
.inquiry-board .primary:hover:not(:disabled) { background:#1c5615 }

.segments { display:inline-flex; padding:3px; gap:2px; border-radius:10px; background:#eaf3e5 }
.inquiry-board .segments button { border:none; background:transparent; color:#56705c; font-weight:600; padding:6px 14px; border-radius:7px }
.inquiry-board .segments button:hover { background:#dfeed7 }
.inquiry-board .segments button[aria-pressed="true"] { background:white; color:var(--leaf); box-shadow:0 1px 3px #1d4a1a1f }

.notice { margin:0; padding:12px 28px; background:#f4fbef; border-block:1px solid var(--mint-line); color:#24552a; font-weight:600; font-size:13px }
.empty { margin:0; padding:28px; color:var(--muted); font-size:13px; border-top:1px solid #edf2ea }
.empty code { padding:1px 6px; border-radius:5px; background:#f1f5ef; font-size:12px }

.inquiries { display:grid; gap:14px; padding:18px 28px 26px; background:#fafcf8; border-top:1px solid #edf2ea }
.inquiry { position:relative; padding:18px 22px 18px 26px; background:white; border:1px solid #e6ede3; border-radius:12px; overflow:hidden }
.inquiry::before { content:''; position:absolute; inset:0 auto 0 0; width:4px; background:#ffb547 }
.inquiry[data-state="answered"]::before { background:var(--lime) }
.inquiry header { display:grid; gap:6px; background:none; border:none }
.tags { display:flex; flex-wrap:wrap; gap:6px }
.tags span { padding:2px 9px; border-radius:999px; font-size:12px; font-weight:600; background:#f1f4f2; color:#5b6b61 }
.tags .answer-state { background:var(--sun); color:var(--sun-ink) }
.inquiry[data-state="answered"] .tags .answer-state { background:#e6f8dc; color:#22661a }
.tags .visibility.open { background:#fff0e3; color:#b4530b }
.tags .product { background:#eef4ff; color:#2f5fae; font-weight:500 }
.inquiry h2 { font-size:16px; color:#183921; letter-spacing:-.3px }
.meta { display:flex; flex-wrap:wrap; gap:4px 14px; margin:0; color:var(--muted); font-size:12.5px }
.body { margin:14px 0; padding:12px 16px; border-radius:4px 12px 12px 12px; background:#f6f8f5; color:#24382a;
  white-space:pre-wrap; line-height:1.7; width:fit-content; min-width:min(100%, 320px); max-width:80ch }
.conflict { margin:0 0 12px; padding:12px 14px; border:1px solid #ffc9c9; background:#fff5f5; border-radius:10px; color:#8c2a31 }
.conflict p { margin:6px 0 10px; white-space:pre-wrap; color:#4a2a2d }
.publicNotice { margin:0 0 10px; padding:9px 14px; border-radius:10px; background:#fff3e6; color:#9a3e0c; font-weight:600; font-size:13px }
.reply { display:flex; gap:10px; align-items:flex-end }
.reply textarea { flex:1; min-height:72px; padding:10px 12px; border:1px solid #d5e2d0; border-radius:10px; font:inherit; line-height:1.6; resize:vertical; background:white }
.more { display:flex; justify-content:center; padding-top:4px }
.more button { padding-inline:20px; color:var(--leaf); font-weight:600 }

@media(max-width:600px){
  .head { padding:20px 16px 18px }
  .notice, .empty { padding-inline:16px }
  .inquiries { padding:14px 12px 20px }
  .inquiry { padding:16px 14px 16px 18px }
  .toolbar input { flex:1 1 100%; width:auto }
  .reply { flex-direction:column; align-items:stretch }
}
@media(prefers-reduced-motion:reduce){ .inquiry-board * { transition:none !important } }
</style>
