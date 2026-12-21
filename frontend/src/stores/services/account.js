export const sections = {
  쇼핑활동: ['주문/배송 조회', '취소/반품/교환 내역', '장바구니', '좋아요', '리뷰', '재입고 알림'],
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

export function newAccount() {
  return { name: '', addresses: [], favorites: [], reviews: [], questions: [], alerts: [], activity: [] }
}

export const faq = [
  ['주문을 취소할 수 있나요?', '주문/배송 조회에서 상품 준비 중까지 주문을 취소할 수 있어요.'],
  ['반품과 교환은 어디서 신청하나요?', '배송 완료된 주문에서 반품 또는 교환을 선택하세요. 신청 상태는 취소/반품/교환 내역에서 확인할 수 있어요.'],
  ['배송비는 얼마인가요?', '상품 합계 3만원 이상은 무료이며, 3만원 미만은 3,000원입니다.'],
  ['매장 재고와 배송지는 연결되나요?', '관심 매장은 상품 재고를 확인할 때 사용해요. 배송지는 주문서에서 별도로 선택하세요.'],
  ['재입고 알림을 어떻게 신청하나요?', '관심 매장에서 품절인 상품의 상세 페이지에서 알림을 신청하세요. 재입고 알림 메뉴에서 매장별 상태를 확인할 수 있어요.'],
]

// MariaDB의 UTC 주문 시각을 한국 시간으로 표시한다.
export function orderLabel(order) {
  const time = new Date(order.date + (/(Z|[+-]\d{2}:?\d{2})$/.test(order.date.slice(10)) ? '' : 'Z'))
  const local = new Date(time.getTime()+9*3600000).toISOString()
  return {
    day: local.slice(0,10).replaceAll('-', '.'),
    number: local.slice(0,19).replace(/\D/g,'')+'-'+String(order.id).padStart(6,'0')
  }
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
