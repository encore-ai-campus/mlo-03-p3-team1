export async function searchProducts(query, signal) {
  const params = new URLSearchParams({ q: query })
  const response = await fetch('/api/v1/user/products/search?' + params, {
    signal,
    cache: 'no-store',
  })
  if (!response.ok) throw new Error('상품 검색 실패')
  const { data } = await response.json()
  if (!Array.isArray(data?.product_ids)) throw new Error('상품 검색 응답 오류')
  return new Set(data.product_ids)
}
