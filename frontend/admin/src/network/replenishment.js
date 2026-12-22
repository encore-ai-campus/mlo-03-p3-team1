import { koreaDate } from './movements.js'

// 누적 비율을 반올림해 상품별 모의 수량 합계를 거점 계획과 일치시킨다.
function distribute(total, weights) {
  if (total == null) return weights.map(() => null)
  const sum = weights.reduce((a,b) => a+b,0)
  let cumulative = 0
  let assigned = 0
  return weights.map(weight => {
    cumulative += weight
    const next = Math.round(total * cumulative / sum)
    const qty = next - assigned
    assigned = next
    return qty
  })
}

export function replenishment(site, items, history, now) {
  const start = koreaDate(now,7)
  const today = koreaDate(now)
  const sales = new Map()
  for (const {date,qty,item} of history) {
    if (date >= start && date < today && qty < 0) {
      sales.set(item.id,(sales.get(item.id) ?? 0) - qty)
    }
  }
  const weekly = items.map(item => sales.get(item.id) ?? 0)
  const weights = weekly.some(Boolean) ? weekly : items.map(() => 1)
  const orders = distribute(site.pending,weights)
  const receipts = distribute(site.expected,weights)
  return items.map((item,i) => {
    const outbound = orders[i] ?? Math.ceil(weekly[i]/7)
    const incoming = receipts[i]
    const remaining = item.quantity - outbound
    const safety = Math.ceil(weekly[i]*2/7)
    const byDay = days => site.days != null && site.days <= days ? incoming ?? 0 : 0
    const short = Math.max(0,-remaining)
    const urgent = Math.max(0,short - byDay(1))
    const reorder = Math.max(urgent,safety - remaining - byDay(3))
    const action = urgent ? '긴급 확보' : short ? '입고 확인' : reorder ? '발주 검토' : '여유'
    return { ...item, outbound, incoming, remaining, safety, short, urgent, reorder, action }
  }).sort((a,b) => b.urgent-a.urgent || b.short-a.short || b.reorder-a.reorder || a.id-b.id)
}
