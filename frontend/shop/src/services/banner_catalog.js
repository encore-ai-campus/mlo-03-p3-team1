// Editorial themes use real catalog products. These are not sales rankings or LOT claims.
export const shopBanners = [
  { id: 'moisture_care', name: '깊은 수분감', style: 'water', kicker: 'SKIN CARE',
    heading: '피부에 차오르는', description: '나에게 맞는 보습 아이템 찾기',
    groups: [/보습|수분|히알루론/, /토너|에센스|세럼|크림|미스트/] },
  { id: 'lip_makeup', name: '맑은 립 컬러', style: 'gloss', kicker: 'MAKE UP',
    heading: '입술 위에 더하는', description: '촉촉하게 빛나는 립 컬러',
    groups: [/틴트|립스틱|립글로스|립밤|립오일|립펜슬/] },
  { id: 'holiday_gifts', name: '명절 선물 고르기', style: 'pink', kicker: 'GIFT SELECTION',
    heading: '마음을 전하는', description: '세트와 향기 아이템을 함께 둘러보세요',
    groups: [/선물|기프트|세트/, /향수|핸드크림|바디로션/] },
  { id: 'heatwave_care', name: '폭염 대비 뷰티', style: 'water', kicker: 'SUMMER CARE',
    heading: '햇볕과 더위에', description: '선케어부터 쿨링·산뜻한 케어까지',
    groups: [/선크림|선스틱|선쿠션|선스크린|썬크림|선세럼|선로션|선케어/, /쿨링|알로에.*(?:수딩|젤)|수딩젤/,
      /데오드란트|기름종이|노세범|피지흡착/] },
  { id: 'sns_beauty', name: 'SNS 뷰티 아이템', style: 'gloss', kicker: 'BEAUTY INSPIRATION',
    heading: '새로운 스타일을', description: '립 컬러와 베이스 메이크업 탐색',
    groups: [/틴트|립스틱|립글로스|립오일/, /쿠션|하이라이터|블러셔/] },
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
