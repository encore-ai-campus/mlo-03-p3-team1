import { width, depth } from './layout'

export const storeSizes = {
  small: { label: '소형', scale: 1 },
  medium: { label: '중형', scale: 1.25 },
  large: { label: '대형', scale: 1.5 },
} as const

export type StoreSize = keyof typeof storeSizes
export type StoreScene = { size: StoreSize; visitor_count: number; running: boolean }
export const defaultStoreScene: StoreScene = { size: 'small', visitor_count: 3, running: true }
export const visitorLimit = 20

export function sceneDimensions(size: StoreSize) {
  const { scale } = storeSizes[size]
  const meters = (value: number) => Number((value * scale).toFixed(1))
  return meters(width) + ' × ' + meters(depth) + 'm'
}

export function storeScenePath(storeCode: string) {
  return '/api/v1/user/store-stock/stores/' + encodeURIComponent(storeCode) + '/scene'
}

export async function loadStoreScene(storeCode: string): Promise<StoreScene> {
  const response = await fetch(storeScenePath(storeCode), {
    cache: 'no-store', signal: AbortSignal.timeout(8000),
  })
  if (!response.ok) throw new Error('매장 설정을 불러오지 못했습니다.')
  const { data } = await response.json()
  if (!data || !Object.hasOwn(storeSizes, data.size) || !Number.isInteger(data.visitor_count)
    || data.visitor_count < 0 || data.visitor_count > visitorLimit) {
    throw new Error('매장 설정을 확인해 주세요.')
  }
  if (data.running !== undefined && typeof data.running !== 'boolean') throw new Error('매장 운영 상태를 확인해 주세요.')
  return { size: data.size, visitor_count: data.visitor_count, running: data.running ?? true }
}
