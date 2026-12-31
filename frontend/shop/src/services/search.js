import { computed, ref, shallowRef, watch } from 'vue'

// 구버전 검색 서버가 모르는 정렬과 대신 쓸 정렬. 자동완성과 검색 결과가 함께 쓴다.
const LEGACY_SORTS = {source_reviews: 'rank'}

// transform: 응답 항목을 화면에서 쓸 값으로 바꾼다(예: 상품 정보 → 화면용 상품 객체).
export function useSearch(path, criteria, delay = 0, transform = items => items, onSuccess = () => {}) {
  const results = shallowRef([])
  const pending = ref(false)
  const failed = ref(false)
  const total = ref(0)
  const hasMore = computed(() => results.value.length < total.value)
  let fetchPage

  watch(criteria, (params, _, cleanup) => {
    results.value = []
    total.value = 0
    pending.value = Boolean(params)
    failed.value = false
    fetchPage = undefined
    if (!params) return

    const controller = new AbortController()
    let requestParams = params
    let page = 1
    let running = false
    fetchPage = async (action = 'initial') => {
      if (running) return
      running = true
      pending.value = true
      failed.value = false
      try {
        const query = new URLSearchParams(requestParams)
        if (page > 1) query.set('page', page)
        const request = () => fetch(`/api/v1/user/${path}?${query}`, {signal:controller.signal, cache:'no-store'})
        let response = await request()
        const legacySort = LEGACY_SORTS[requestParams.sort]
        if (page === 1 && response.status === 422 && legacySort) {
          // 배포 중 구버전이 새 정렬을 거부하면 모든 페이지를 구버전 정렬로 받는다.
          query.set('sort', legacySort)
          response = await request()
          if (response.ok) requestParams = {...requestParams, sort:legacySort}
        }
        if (!response.ok) throw new Error('Search failed')
        const { data } = await response.json()
        const items = Array.isArray(data) ? data : data?.items
        if (!Array.isArray(items)) throw new Error('Invalid search response')
        if (!controller.signal.aborted) {
          results.value = [...results.value, ...transform(items)]
          total.value = Array.isArray(data) ? data.length : data.total
          // The response was applied; aborted and failed searches produce no success event.
          try { onSuccess({ params, page, total: total.value, action }) } catch {}
          page++
        }
      } catch {
        if (!controller.signal.aborted) failed.value = true
      } finally {
        running = false
        if (!controller.signal.aborted) pending.value = false
      }
    }
    const timer = delay ? setTimeout(fetchPage, delay) : null
    if (!delay) fetchPage()
    cleanup(() => {
      clearTimeout(timer)
      controller.abort()
    })
  }, { immediate: true })

  return {
    results, total, pending, failed, hasMore,
    loadMore: () => !pending.value && hasMore.value && fetchPage?.('load_more'),
    retry: () => failed.value && fetchPage?.('retry'),
  }
}
