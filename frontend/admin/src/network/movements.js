const dayMs = 86400000
const koreaOffset = 9 * 3600000

export function koreaDate(now, daysAgo = 0) {
  return new Date(now + koreaOffset - daysAgo * dayMs).toISOString().slice(0,10)
}

// 원장이 없는 시뮬레이션용. 날짜와 거점·상품 ID에 고정된 수량으로 현재 잔량에서 역산한다.
export function movements(site, items, now) {
  const rows = []
  const day = Math.floor((now + koreaOffset) / dayMs)
  const minute = Math.floor((now + koreaOffset) % dayMs / 60000)
  for (const item of items) {
    let seed = 0
    for (const ch of site + '/' + item.id) seed = (Math.imul(31,seed) + ch.charCodeAt(0)) >>> 0
    let balance = item.quantity
    for (let i=0; i<30; i++) {
      const n = Math.imul((seed ^ (day-i)), 2654435761) >>> 0
      if (n % 3 === 0) continue
      const time = (n >>> 7) % 1440
      if (!i && time > minute) continue
      const incoming = Boolean(n & 1) && balance > 0
      const amount = 1 + (n >>> 16) % 12
      const qty = incoming ? Math.min(balance, amount) : -amount
      rows.push({ item, date:koreaDate(now,i), time:new Date(time*60000).toISOString().slice(11,16),
        kind:incoming ? '입고' : '출고', qty, balance })
      balance -= qty
    }
  }
  return rows.sort((a,b) => b.date.localeCompare(a.date) || b.time.localeCompare(a.time))
}

export function matchesProduct(item, search) {
  const q = search.trim().toLowerCase()
  return !q || String(item.id) === q || (item.brand + ' ' + item.name).toLowerCase().includes(q)
}

export function filterMovements(rows, start, end, kind, search) {
  return rows.filter(r => r.date >= start && r.date <= end && (!kind || r.kind === kind)
    && matchesProduct(r.item,search))
}

export function summarizeMovements(rows) {
  let inbound = 0, outbound = 0
  for (const {qty} of rows) {
    if (qty > 0) inbound += qty
    else outbound -= qty
  }
  return { inbound, outbound, net: inbound-outbound }
}
