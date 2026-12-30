const fields = ['recipient', 'zip', 'street', 'detail']
export const sameAddress = (a, b) => fields.every(field => (a?.[field] || '').trim() === (b?.[field] || '').trim())
export function cleanAddress(address) {
  return Object.fromEntries(fields.map(field => [field, (address?.[field] || '').trim()]))
}
export function deliveryRegion(postcode) {
  if (!/^[0-9]{5}$/.test(postcode) || Number(postcode.slice(0, 2)) < 1) return null
  const prefix = Number(postcode.slice(0, 2))
  // Same six delivery areas used by common.stock.ledger.region_of; no default area.
  return [[23, 1], [26, 2], [35, 5], [53, 4], [62, 3], [63, 6]].find(([upper]) => prefix <= upper)?.[1] ?? null
}
export async function fetchRecentAddresses() {
  const response = await fetch('/api/v1/user/auth/delivery-addresses', {
    credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(10000),
  })
  if (!response.ok) throw Error('최근 배송지를 불러오지 못했어요. 저장된 배송지를 선택하거나 직접 입력해 주세요.')
  return (await response.json()).data || []
}
