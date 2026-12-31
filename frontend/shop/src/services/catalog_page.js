import { ref, shallowRef, watch } from 'vue'
import { installCatalog, productDisplay } from './catalog.js'
import { menuCategories } from './category_menu.js'

export function categoryIds(group, sub, theme) {
  if (!group && !theme) return []
  return menuCategories.filter(c => {
    if (!c.parent) return false
    if (theme) return c.name.includes(theme) || menuCategories.some(p => p.id === c.parent && p.name.includes(theme))
    return c.parent === group && (!sub || c.name === sub)
  }).map(c => c.id)
}

export function useCatalogPage(criteria, refreshStock) {
  const items = shallowRef([])
  const brands = shallowRef([])
  const total = ref(0)
  const pending = ref(false)
  const checkingStock = ref(false)
  const failed = ref(false)
  const attempt = ref(0)

  async function checkStock() {
    const pageItems = items.value
    if (checkingStock.value || !pageItems.length) return
    checkingStock.value = true
    try {
      await refreshStock(pageItems.map(p => p.id))
    } finally {
      if (items.value === pageItems) checkingStock.value = false
    }
  }

  watch([criteria, attempt], async ([params], previous, cleanup) => {
    items.value = []
    checkingStock.value = false
    failed.value = false
    pending.value = Boolean(params)
    if (!params || params.page === 1) total.value = 0
    if (!params || params.group !== previous?.[0]?.group || params.sub !== previous?.[0]?.sub) brands.value = []
    if (!params) return
    const controller = new AbortController()
    cleanup(() => controller.abort())
    const {page, pageSize, sort, theme, group, sub, tool, selected} = params
    const query = new URLSearchParams({page, page_size: pageSize, sort})
    if (theme) query.set('theme', theme)
    if (tool) query.set('tool', tool)
    for (const id of categoryIds(group, sub, theme)) query.append('category_id', id)
    for (const name of selected) query.append('brand', name)
    try {
      const response = await fetch('/api/v1/user/products?' + query, {
        signal: controller.signal, cache: 'no-store',
      })
      if (!response.ok) throw new Error('상품 목록 조회 실패')
      const {data} = await response.json()
      if (controller.signal.aborted) return
      // 순차 배포 중 이전 서버가 쿼리를 무시해 전체 응답을 주면 그대로 재사용한다.
      if (Array.isArray(data.products)) {
        installCatalog(data)
        return
      }
      if (!Array.isArray(data.items) || !Number.isInteger(data.total)) throw new Error('잘못된 상품 목록')
      // 이전 페이지의 카드나 이미지 주소를 전체 상품 저장소에 계속 쌓지 않는다.
      items.value = data.items.map(p => ({...p, ...productDisplay(p)}))
      total.value = data.total
      brands.value = (data.brands || []).filter(Boolean).sort((a, b) => a.localeCompare(b, 'ko'))
      void checkStock()
    } catch {
      if (!controller.signal.aborted) failed.value = true
    } finally {
      if (!controller.signal.aborted) pending.value = false
    }
  }, {immediate: true})
  return {items, brands, total, pending, failed, checkingStock, checkStock, retry: () => attempt.value++}
}
