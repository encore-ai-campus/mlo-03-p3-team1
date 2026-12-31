const ko = new Intl.Collator('ko-KR', { numeric: true })
const sizes = { small: 0, medium: 1, large: 2 }
const byName = (a, b) => ko.compare(a.name, b.name) || ko.compare(a.warehouse_id, b.warehouse_id)

export function storeRegion(store) {
  return store.address?.trim().split(/\s+/, 1)[0] || '주소 미등록'
}

export function storeRegionOptions(stores) {
  const counts = new Map()
  for (const store of stores) {
    const region = storeRegion(store)
    counts.set(region, (counts.get(region) ?? 0) + 1)
  }
  return [...counts].sort(([a], [b]) => ko.compare(a, b))
}

const orders = {
  name: byName,
  'name-desc': (a, b) => byName(b, a),
  region: (a, b) => ko.compare(storeRegion(a), storeRegion(b)),
  'visitors-desc': (a, b) => b.visitor_count - a.visitor_count,
  'visitors-asc': (a, b) => a.visitor_count - b.visitor_count,
  'size-desc': (a, b) => sizes[b.size] - sizes[a.size],
  'size-asc': (a, b) => sizes[a.size] - sizes[b.size],
}

export function filterAndSortStores(stores, { query = '', region = '', size = '', state = '', sort = 'name' } = {}) {
  const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean)
  const order = Object.hasOwn(orders, sort) ? orders[sort] : byName
  return stores.filter(store => {
    if (region && storeRegion(store) !== region) return false
    if (size && store.size !== size) return false
    if (state && store.running !== (state === 'running')) return false
    const label = [store.name, store.warehouse_id, store.address].join(' ').toLowerCase()
    return terms.every(term => label.includes(term))
  }).sort((a, b) => order(a, b) || byName(a, b))
}
