import { ref, watch } from 'vue'

const regions = {2: '강원', 3: '전라', 4: '경상', 5: '충청', 6: '제주'}

export function storeDisplayName({name, address}) {
  const suffix = name.match(/ · (\d+(?:-\d+)?)$/)
  const buildingNumber = address?.trim().split(/\s+/).at(-1)
  return suffix && suffix[1] === buildingNumber ? name.slice(0, suffix.index) : name
}

export function storeLocation({region_id, address}) {
  if (region_id !== 1) return {region: regions[region_id], city: ''}
  const [province, city = ''] = (address || '').split(/\s+/)
  if (province.startsWith('서울')) return {region: '서울', city: ''}
  if (province.startsWith('인천')) return {region: '인천', city: ''}
  return {region: '경기', city}
}

export function useStockRequest(path) {
  const data = ref(null)
  const loading = ref(false)
  const failed = ref(false)
  const attempt = ref(0)

  watch([path, attempt], async ([url], _, onCleanup) => {
    data.value = null
    failed.value = false
    loading.value = Boolean(url)
    if (!url) return

    const controller = new AbortController()
    onCleanup(() => controller.abort())
    try {
      const response = await fetch('/api/v1/user/store-stock/' + url, {
        cache: 'no-store',
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(15000)]),
      })
      if (!response.ok) throw new Error('재고 조회에 실패했습니다.')
      const result = await response.json()
      if (!controller.signal.aborted) data.value = result.data
    } catch {
      if (!controller.signal.aborted) failed.value = true
    } finally {
      if (!controller.signal.aborted) loading.value = false
    }
  }, {immediate: true})

  return {data, loading, failed, retry: () => attempt.value++}
}
