// 관리자 주문 관리 API 호출과 단계 표시 규칙. 토큰은 메모리에만 두고 저장하지 않는다.
export const stages = ['주문 접수', '상품 준비 중', '배송 중', '배송 완료']
export const FINAL_STAGE = stages.length - 1

export const claimStatuses = ['신청', '완료', '거절']

export function stageLabel(order) {
  if (order.claim_type === '취소') return '취소 완료'
  if (order.claim_type) return `${order.claim_type} ${order.claim_status || '신청'}`
  return stages[order.stage] ?? '-'
}

// 반품·교환 신청만 관리자가 완료(회수 확인) 또는 거절로 처리한다. 취소는 신청 즉시 완료된다.
export function canResolve(order) {
  return ['반품', '교환'].includes(order.claim_type) && (order.claim_status || '신청') === '신청'
}

// DB 시각은 시간대 없이 UTC로 내려온다. 고객 화면과 같이 UTC로 해석해 한국 시각으로 표시한다.
export function orderTime(value) {
  const time = new Date(value + (/(Z|[+-]\d{2}:?\d{2})$/.test(value.slice(10)) ? '' : 'Z'))
  return time.toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', dateStyle: 'short', timeStyle: 'short' })
}

export function canAdvance(order) {
  return !order.claim_type && order.stage < FINAL_STAGE
}

async function request(path, token, body) {
  const response = await fetch('/api/v1/admin/orders' + path, {
    method: body ? 'POST' : 'GET',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json', 'X-Admin-Token': token },
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(15000),
  })
  let json = null
  try { json = await response.json() } catch {}
  if (!response.ok) throw new Error(json?.error?.message || '주문 서비스에 연결하지 못했습니다.')
  return json.data
}

export function listOrders(token, stage, claimStatus = '') {
  const query = new URLSearchParams({ limit: '100' })
  if (stage !== '') query.set('stage', String(stage))
  if (claimStatus) query.set('claim_status', claimStatus)
  return request('?' + query, token)
}

export function advanceOrder(token, order) {
  return request(`/${order.order_id}/stage`, token, { expected_stage: order.stage })
}

export function resolveClaim(token, order, decision) {
  return request(`/${order.order_id}/claim`, token, { decision })
}
