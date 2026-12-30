// Editorial themes use real catalog products. These are not sales rankings or LOT claims.
export const shopBanners = [
  { id: 'holiday_gifts', name: '설날', subtitle: '설날 필수 아이템', style: 'seollal', kicker: 'HAPPY SEOLLAL',
    heading: '설날을 더 특별하게', description: '설빔 입은 상효님 캐릭터와 함께 설 선물을 골라보세요',
    groups: [/선물|기프트|세트/, /향수|핸드크림|바디로션/] },
  { id: 'sns_beauty', name: 'SNS 뷰티 아이템', style: 'sns', kicker: 'BEAUTY INSPIRATION',
    heading: '새로운 스타일을', description: '립 컬러와 베이스 메이크업 탐색',
    groups: [/틴트|립스틱|립글로스|립오일/, /쿠션|하이라이터|블러셔/] },
  { id: 'moisture_care', name: '깊은 수분감', style: 'water', kicker: 'SKIN CARE',
    heading: '피부에 차오르는', description: '나에게 맞는 보습 아이템 찾기',
    groups: [/보습|수분|히알루론/, /토너|에센스|세럼|크림|미스트/] },
  { id: 'lip_makeup', name: '맑은 립 컬러', style: 'gloss', kicker: 'MAKE UP',
    heading: '입술 위에 더하는', description: '촉촉하게 빛나는 립 컬러',
    groups: [/틴트|립스틱|립글로스|립밤|립오일|립펜슬/] },
]

export const findBanner = id => shopBanners.find(banner => banner.id === id)

export function selectBannerProducts(products, bannerId, stock = {}, limit = 80) {
  const banner = findBanner(bannerId)
  if (!banner) return []
  const buckets = banner.groups.map(() => [])
  for (const product of products) {
    const quantity = stock[product.id] ?? product.stock
    if (!Number.isInteger(quantity) || quantity <= 0) continue
    // Bracketed marketing copy and bonus gifts must not classify the main product.
    const mainName = product.name.replace(/\[[^\]]*\]/g, ' ').replace(/\([^)]*\)/g, ' ')
    if (/공병|향수케이스|퍼퓸팟/.test(mainName)) continue
    const labels = [mainName, ...(product.paths || []).map(path => path.sub)].join(' ')
    const group = banner.groups.findIndex(pattern => pattern.test(labels))
    if (group >= 0) buckets[group].push(product)
  }
  // Interleave useful product types instead of filling the entire page with one type.
  const result = []
  for (let row = 0; result.length < limit; row++) {
    let found = false
    for (const bucket of buckets) {
      if (bucket[row] && result.length < limit) { result.push(bucket[row]); found = true }
    }
    if (!found) break
  }
  return result
}
