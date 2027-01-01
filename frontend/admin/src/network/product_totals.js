// 재고 표에 지금 보이는 상품의 전체(전국) 재고. 모든 상품을 합산하면 수십 초가 걸려 보이는 상품만 읽는다.
import { shallowRef } from 'vue'

export function createTotals(read) {
  const totals = shallowRef({})
  let version = 0 // clear() 전에 보낸 조회의 늦은 답을 가려낸다.
  return {
    /** 아직 모르면 undefined. */
    of: id => totals.value[id],
    async load(ids) {
      const missing = ids.filter(id => !(id in totals.value))
      if (!missing.length) return
      const started = version
      try {
        const found = await read(missing)
        if (started === version) totals.value = { ...totals.value, ...found }
      } catch {
        // 참고로 보여 주는 값이라 실패하면 '—'로 두고, 다시 보일 때 다시 묻는다.
      }
    },
    clear() {
      version += 1
      totals.value = {}
    },
  }
}
