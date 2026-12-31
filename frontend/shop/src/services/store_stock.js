import { ref, watch } from 'vue'
import { shopName } from './shop_name.js'

const regions = {2: '강원', 3: '전라', 4: '경상', 5: '충청', 6: '제주'}

export function locationErrorMessage(error) {
  if (error?.code === 1) return '위치 권한이 꺼져 있어요. 주소창의 사이트 설정에서 위치를 허용하거나 지역과 매장을 직접 선택해 주세요.'
  if (error?.code === 2) return '기기에서 현재 위치를 받지 못했어요. 네트워크와 기기의 위치 설정을 확인하거나 지역과 매장을 직접 선택해 주세요.'
  if (error?.code === 3) return '위치 확인 시간이 초과됐어요. 위치 권한을 확인한 뒤 다시 시도하거나 지역과 매장을 직접 선택해 주세요.'
  return '현재 위치를 확인하지 못했어요. 지역과 매장을 직접 선택해 주세요.'
}

export function dongLevelAddress(result) {
  if (!result || result.lookupSource !== 'coordinates') return ''
  const administrative = result.localityInfo?.administrative ?? []
  const dong = administrative.find(item => /(?:동|읍|면|리)$/.test(item.name || ''))?.name
    || [result.locality, result.city].find(value => /(?:동|읍|면|리)$/.test(value || ''))
  if (!dong) return ''
  return [...new Set([result.principalSubdivision, result.city, dong].filter(Boolean))].join(' ')
}

export async function reverseGeocodeCoordinates({lat, lon}, fetchImpl = fetch) {
  const url = new URL('https://api.bigdatacloud.net/data/reverse-geocode-client')
  url.searchParams.set('latitude', String(lat))
  url.searchParams.set('longitude', String(lon))
  url.searchParams.set('localityLanguage', 'ko')
  const response = await fetchImpl(url, {credentials: 'omit', referrerPolicy: 'no-referrer'})
  if (!response.ok) throw new Error('현재 위치 주소를 확인하지 못했어요.')
  return dongLevelAddress(await response.json())
}

export function storeDisplayName({name, address}) {
  const suffix = name.match(/ · (\d+(?:-\d+)?)$/)
  const buildingNumber = address?.trim().split(/\s+/).at(-1)
  const display = suffix && suffix[1] === buildingNumber ? name.slice(0, suffix.index) : name
  return shopName(display).replace(/(엄니도영\s*){2,}/g, '엄니도영 ')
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
