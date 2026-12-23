// 상품 상세의 회원 리뷰·공개 상품 Q&A 조회. 한 번에 10건씩, "더 보기"로 이어 받는다.
export const BOARD_PAGE = 10

export function boardPage(board, offset) {
  return { ...board, items: board.items.slice(offset, offset + BOARD_PAGE) }
}

export async function fetchProductStats(id) {
  const response = await fetch(`/api/v1/user/products/${id}/stats`, {
    cache: 'no-store', signal: AbortSignal.timeout(15000),
  })
  if (!response.ok) throw new Error('상품 상세 조회 실패')
  return (await response.json()).data
}

export async function fetchBoard(kind, productId, offset = 0) {
  const response = await fetch(`/api/v1/user/products/${productId}/${kind}?limit=${BOARD_PAGE}&offset=${offset}`,
    {cache: 'no-store'})
  const json = await response.json().catch(() => null)
  if (!response.ok || !json?.data) throw new Error(json?.error?.message || '목록을 불러오지 못했어요.')
  return json.data
}

// 이미 받은 목록 뒤에 다음 페이지를 붙인다. 그 사이 새 글이 생겨 밀린 항목은 한 번만 남긴다.
export function appendBoard(list, page, key) {
  const seen = new Set(list.map(key))
  return [...list, ...page.filter(item => !seen.has(key(item)))]
}
