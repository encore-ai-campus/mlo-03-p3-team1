// 관리자 문의 관리 API 호출과 표시 규칙.
import { adminRequest } from '../shared/admin_api.js'

const BASE = '/api/v1/admin/inquiries'

export const answerFilters = [['', '전체 문의'], ['false', '답변 대기'], ['true', '답변 완료']]

export function inquiryLabel(inquiry) {
  return (inquiry.category ? `[${inquiry.category}] ` : '') + inquiry.title
}

export function listInquiries(token, answered = '') {
  const query = new URLSearchParams({ limit: '100' })
  if (answered) query.set('answered', answered)
  return adminRequest(`${BASE}?${query}`, token)
}

// 화면에서 본 기존 답변을 함께 보내 다른 관리자가 먼저 바꾼 답변을 덮어쓰지 않게 한다.
export function answerInquiry(token, inquiry, answer) {
  return adminRequest(`${BASE}/${inquiry.inquiry_id}/answer`, token,
    { answer, expected_answer: inquiry.answer ?? null })
}
