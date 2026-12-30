// 관리자 주문 관리 API 호출과 단계 표시 규칙.
import { adminRequest } from '../shared/admin_api.js'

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

const shipmentLabels = {
  REQUESTED: '피킹 대기', PICKING: '피킹 중', PICKED: '피킹 완료', PACKING: '포장 중', PACKED: '포장 완료',
  SHIPPED: '출고 완료', DELIVERED: '배송 완료', CANCELED: '출고 취소'
}

export function shipmentLabel(order) {
  return shipmentLabels[order.shipment_status] ?? order.shipment_status ?? ''
}

const inProgress = order => !order.claim_type && order.stage < FINAL_STAGE

export function canAdvance(order) {
  return inProgress(order) && !order.shipment_status
}

// 출고 작업이 있는 주문은 피킹·포장·출고 작업으로만 단계가 바뀐다. 서버도 직접 변경을 409로 거절한다.
export function movesByShipment(order) {
  return inProgress(order) && Boolean(order.shipment_status)
}

function request(path, body) {
  return adminRequest('/api/v1/admin/orders' + path, body)
}

export function listOrders(stage, claimStatus = '') {
  const query = new URLSearchParams({ limit: '100' })
  if (stage !== '') query.set('stage', String(stage))
  if (claimStatus) query.set('claim_status', claimStatus)
  return request('?' + query)
}

export function advanceOrder(order) {
  return request(`/${order.order_id}/stage`, { expected_stage: order.stage })
}

export function resolveClaim(order, decision) {
  return request(`/${order.order_id}/claim`, { decision })
}
