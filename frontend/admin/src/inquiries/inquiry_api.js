// 관리자 문의 관리 API 호출과 표시·초안 규칙.
import { adminRequest } from '../shared/admin_api.js'

const BASE = '/api/v1/admin/inquiries'
export const PAGE_SIZE = 50

export const answerFilters = [['false', '답변 대기'], ['true', '답변 완료'], ['', '전체 문의']]

// 공개 문의는 질문과 답변이 상품 상세에 공개된다. 답변 작성 전에 담당자가 알 수 있게 표시한다.
export const PUBLIC_ANSWER_NOTICE = '답변이 상품 상세에 공개됩니다. 개인정보를 입력하지 마세요.'
export function visibilityLabel(inquiry) {
  return inquiry.is_public ? '공개' : '비공개'
}

export function inquiryLabel(inquiry) {
  return (inquiry.category ? `[${inquiry.category}] ` : '') + inquiry.title
}

// 최신 문의부터 PAGE_SIZE건씩 받는다. 다음 페이지는 마지막으로 받은 문의번호(beforeId)보다 작은 문의다.
// 앞쪽 문의에 답변해 답변 대기 목록에서 빠져도 다음 페이지가 밀리거나 누락되지 않는다.
export function listInquiries(token, answered = '', beforeId = null) {
  const query = new URLSearchParams({ limit: String(PAGE_SIZE) })
  if (answered) query.set('answered', answered)
  if (beforeId) query.set('before_id', String(beforeId))
  return adminRequest(`${BASE}?${query}`, token)
}

export function getInquiry(token, inquiryId) {
  return adminRequest(`${BASE}/${inquiryId}`, token)
}

// 화면에서 본 기존 답변을 함께 보내 다른 관리자가 먼저 바꾼 답변을 덮어쓰지 않게 한다.
export function answerInquiry(token, inquiry, answer) {
  return adminRequest(`${BASE}/${inquiry.inquiry_id}/answer`, token,
    { answer, expected_answer: inquiry.answer ?? null })
}

// 이미 받은 목록 뒤에 다음 페이지를 붙인다. 중복 문의는 한 번만 둔다.
export function appendPage(list, page) {
  const seen = new Set(list.map(inquiry => inquiry.inquiry_id))
  return [...list, ...page.filter(inquiry => !seen.has(inquiry.inquiry_id))]
}

// 목록을 새로 받을 때 초안을 맞춘다. drafts는 입력 중인 답변, pristine은 그 초안을 채울 때의 서버 답변이다.
// 손대지 않은 초안만 최신 서버 답변으로 바꾸고, 관리자가 고친 초안(저장 전·저장 실패)은 그대로 둔다.
export function syncDrafts(drafts, pristine, inquiries) {
  for (const inquiry of inquiries) {
    const id = inquiry.inquiry_id
    const server = inquiry.answer ?? ''
    if (!(id in drafts) || drafts[id] === pristine[id]) {
      drafts[id] = server
      pristine[id] = server
    }
  }
}
