export const sections = {
  쇼핑활동: ['주문/배송 조회', '취소/반품/교환 내역', '장바구니', '좋아요', '리뷰'],
  마이정보: ['회원정보 수정', '배송지', '관심 매장 관리', '개인정보 이용·제공 내역', '회원탈퇴'],
  문의: ['1:1 문의내역', '상품 Q&A 내역'],
}

export const accountPages = ['마이페이지', '고객센터', '로그인', '주문 상세',
  ...Object.values(sections).flat().filter(name => name !== '장바구니')]

export const stages = ['주문 완료', '상품 준비 중', '배송 중', '배송 완료']
export function orderStatus(order) {
  if (order.cancelled) return '취소 완료'
  return order.claim || stages[order.stage || 0]
}

// 고객이 직접 취소할 수 있는 주문인지. 서버가 출고 상태까지 보고 정한 값을 쓴다.
// 값을 보내지 않는 이전 서버에서는 주문 단계로 판단한다.
export function canCancel(order) {
  return order.cancellable ?? (order.stage || 0) < 2
}

// 이 상품의 리뷰를 쓸 수 있는 주문 ID. 배송 완료되고 취소·반품·교환 신청이 없으며 아직 리뷰를 쓰지 않은 주문만 해당한다.
export function reviewableOrder(orders, reviews, productId) {
  return orders.find(order => orderStatus(order) === stages[3] && order.items[productId]
    && !reviews.some(r => r.order === order.id && r.id === productId))?.id ?? null
}

// 이 상품의 리뷰를 쓸 수 없는 이유. reviewableOrder가 주문을 찾지 못했을 때 보여 준다.
export function reviewBlockedReason(orders, reviews, productId) {
  if (reviews.some(r => r.id === productId)) return '이미 리뷰를 썼어요. 마이페이지의 리뷰에서 고칠 수 있어요.'
  const bought = orders.filter(order => order.items[productId] && !order.cancelled)
  if (!bought.length) return '구매 이력이 없습니다.'
  // 신청이 거절된 주문도 서버가 리뷰를 받지 않는다. 배송을 기다리는 다른 주문이 있으면 배송 완료 안내가 맞다.
  if (bought.length && bought.every(order => order.claim)) return '반품·교환을 신청한 주문은 리뷰를 쓸 수 없어요.'
  return '이 상품을 주문하고 배송이 완료되면 리뷰를 쓸 수 있어요.'
}

export function newAccount() {
  return { name: '', addresses: [], favorites: [], reviews: [], questions: [], alerts: [], activity: [] }
}

// MariaDB의 UTC 주문 시각을 한국 시간으로 표시한다.
export function orderLabel(order) {
  const time = new Date(order.date + (/(Z|[+-]\d{2}:?\d{2})$/.test(order.date.slice(10)) ? '' : 'Z'))
  const local = new Date(time.getTime()+9*3600000).toISOString()
  return {
    day: local.slice(0,10).replaceAll('-', '.'),
    number: local.slice(0,19).replace(/\D/g,'')+'-'+String(order.id).padStart(6,'0')
  }
}

// DB의 UTC 시각을 한국 날짜(YYYY.MM.DD)로 표시한다.
export function koreaDay(value) {
  const time = new Date(value + (/(Z|[+-]\d{2}:?\d{2})$/.test(value.slice(10)) ? '' : 'Z'))
  return new Date(time.getTime() + 9 * 3600000).toISOString().slice(0, 10).replaceAll('-', '.')
}

export function shortTitle(name, count) {
  const chars=Array.from(name)
  return chars.slice(0,20).join('')+(chars.length>20?'...':'')+(count>1?' 외 '+(count-1)+'건':'')
}

export function orderPeriod(months, now=new Date()){
  if(!months)return {start:'',end:''}
  const today=new Date(now.getTime()+9*3600000)
  const end=today.toISOString().slice(0,10)
  const start=new Date(today)
  const day=start.getUTCDate()
  start.setUTCDate(1)
  start.setUTCMonth(start.getUTCMonth()-months)
  const monthEnd=new Date(Date.UTC(start.getUTCFullYear(),start.getUTCMonth()+1,0)).getUTCDate()
  start.setUTCDate(Math.min(day,monthEnd))
  return {start:start.toISOString().slice(0,10),end}
}
