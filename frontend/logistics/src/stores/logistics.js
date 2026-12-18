import { reactive, watch } from 'vue'

export function dateOffset(days = 0) {
  const date = new Date()
  date.setDate(date.getDate() + days)
  const offset = date.getTimezoneOffset() * 60_000
  return new Date(date.getTime() - offset).toISOString().slice(0, 10)
}

const today = dateOffset()
const seeds = {
  products: [
    { id: 'SKU-1001', name: '시카 리페어 크림 50ml', brand: '온리프', category: '스킨케어', option: '50ml', price: 24000, supplier: '온리프 코스메틱', barcode: '8800000010018', safety: 50, status: 'active' },
    { id: 'SKU-1002', name: '데일리 선 세럼 SPF50+', brand: '그린데이', category: '선케어', option: '40ml', price: 21000, supplier: '그린데이 랩', barcode: '8800000010025', safety: 60, status: 'active' },
    { id: 'SKU-1003', name: '바이옴 젤 클렌저', brand: '모아랩', category: '클렌징', option: '150ml', price: 16500, supplier: '모아랩', barcode: '8800000010032', safety: 25, status: 'active' },
    { id: 'SKU-1004', name: '비타민 C 브라이트닝 앰플', brand: '온리프', category: '스킨케어', option: '30ml', price: 29000, supplier: '온리프 코스메틱', barcode: '8800000010049', safety: 30, status: 'active' },
    { id: 'SKU-1005', name: '수딩 토너 패드', brand: '모아랩', category: '스킨케어', option: '60매', price: 18000, supplier: '모아랩', barcode: '8800000010056', safety: 30, status: 'active' },
  ],
  centers: [
    { id: 'ICN', name: '인천 물류센터', address: '인천광역시 중구', status: 'active' },
    { id: 'YIN', name: '용인 물류센터', address: '경기도 용인시 처인구', status: 'active' },
  ],
  locations: [
    { id: 'ICN-A-01', center: 'ICN', zone: 'A', rack: '01', shelf: '01' },
    { id: 'ICN-B-02', center: 'ICN', zone: 'B', rack: '02', shelf: '01' },
    { id: 'YIN-A-01', center: 'YIN', zone: 'A', rack: '01', shelf: '01' },
  ],
  inventory: [
    { id: 'ST-101', sku: 'SKU-1001', center: 'ICN', location: 'ICN-A-01', lot: 'LOT-260801', manufactured: dateOffset(-110), expires: dateOffset(140), actual: 125, reserved: 16, defective: 4 },
    { id: 'ST-102', sku: 'SKU-1002', center: 'ICN', location: 'ICN-B-02', lot: 'LOT-260817', manufactured: dateOffset(-95), expires: dateOffset(19), actual: 38, reserved: 4, defective: 1 },
    { id: 'ST-103', sku: 'SKU-1003', center: 'YIN', location: 'YIN-A-01', lot: 'LOT-261105', manufactured: dateOffset(-35), expires: dateOffset(330), actual: 83, reserved: 0, defective: 0 },
    { id: 'ST-104', sku: 'SKU-1004', center: 'ICN', location: 'ICN-A-01', lot: 'LOT-261002', manufactured: dateOffset(-60), expires: dateOffset(240), actual: 19, reserved: 0, defective: 1 },
    { id: 'ST-105', sku: 'SKU-1005', center: 'YIN', location: 'YIN-A-01', lot: 'LOT-260911', manufactured: dateOffset(-85), expires: dateOffset(-2), actual: 12, reserved: 0, defective: 0 },
    { id: 'ST-106', sku: 'SKU-1001', center: 'ICN', location: 'ICN-B-02', lot: 'LOT-261003', manufactured: dateOffset(-55), expires: dateOffset(260), actual: 75, reserved: 0, defective: 0 },
  ],
  inbound: [
    { id: 'IN-1048', sku: 'SKU-1001', center: 'ICN', supplier: '온리프 코스메틱', quantity: 120, date: today, status: 'requested' },
    { id: 'IN-1047', sku: 'SKU-1002', center: 'ICN', supplier: '그린데이 랩', quantity: 80, good: 78, bad: 2, date: today, status: 'inspecting' },
    { id: 'IN-1046', sku: 'SKU-1003', center: 'YIN', supplier: '모아랩', quantity: 100, good: 100, bad: 0, date: dateOffset(-1), status: 'completed', stockId: 'ST-103' },
    { id: 'IN-1045', sku: 'SKU-1001', center: 'ICN', supplier: '온리프 코스메틱', quantity: 75, good: 75, bad: 0, date: dateOffset(-2), status: 'completed', stockId: 'ST-106' },
  ],
  orders: [
    { id: 'ORD-7821', customer: '김○○', address: '서울시 마포구', items: [{ sku: 'SKU-1001', quantity: 8 }, { sku: 'SKU-1002', quantity: 2 }], date: today, payment: 'paid', status: 'pending' },
    { id: 'ORD-7820', customer: '이○○', address: '인천시 연수구', items: [{ sku: 'SKU-1001', quantity: 16 }, { sku: 'SKU-1002', quantity: 4 }], date: today, center: 'ICN', payment: 'paid', status: 'confirmed', allocations: [{ stockId: 'ST-101', quantity: 16 }, { stockId: 'ST-102', quantity: 4 }] },
    { id: 'ORD-7819', customer: '박○○', address: '경기도 성남시', items: [{ sku: 'SKU-1003', quantity: 3 }], date: today, center: 'YIN', payment: 'paid', status: 'confirmed', allocations: [{ stockId: 'ST-103', quantity: 3 }] },
    { id: 'ORD-7818', customer: '최○○', address: '서울시 광진구', items: [{ sku: 'SKU-1004', quantity: 5 }], date: dateOffset(-1), center: 'ICN', payment: 'paid', status: 'completed', allocations: [{ stockId: 'ST-104', quantity: 5 }] },
    { id: 'ORD-7817', customer: '정○○', address: '서울시 종로구', items: [{ sku: 'SKU-1002', quantity: 2 }], date: dateOffset(-2), payment: 'failed', status: 'failed' },
  ],
  outbound: [
    { id: 'OUT-3062', orderId: 'ORD-7820', center: 'ICN', date: today, status: 'requested' },
    { id: 'OUT-3061', orderId: 'ORD-7819', center: 'YIN', date: today, status: 'shipped', shippedAt: today },
    { id: 'OUT-3060', orderId: 'ORD-7818', center: 'ICN', date: dateOffset(-1), status: 'shipped', shippedAt: dateOffset(-1) },
  ],
  delivery: [
    { id: 'SHP-5224', orderId: 'ORD-7819', center: 'YIN', carrier: 'OMNI 택배', tracking: '632011000224', date: today, due: dateOffset(1), status: 'in_transit' },
    { id: 'SHP-5223', orderId: 'ORD-7818', center: 'ICN', carrier: 'OMNI 택배', tracking: '632011000223', date: dateOffset(-1), due: today, status: 'delivered' },
  ],
  returns: [],
  history: [
    { id: 'EV-3', section: 'outbound', recordId: 'OUT-3061', action: '출고 확정', timestamp: `${today}T09:40:00`, actor: '데모 관리자' },
    { id: 'EV-2', section: 'inbound', recordId: 'IN-1047', action: '검수 기록', timestamp: `${today}T09:15:00`, actor: '데모 관리자' },
    { id: 'EV-1', section: 'delivery', recordId: 'SHP-5223', action: '배송 완료', timestamp: `${today}T08:50:00`, actor: '데모 관리자' },
  ],
}

const pastVolumes = [7, 11, 8, 14, 10, 13]
for (const [index, volume] of pastVolumes.entries()) {
  const date = dateOffset(index - pastVolumes.length)
  for (let entry = 0; entry < volume; entry += 1) {
    const serial = 7000 + index * 20 + entry
    const orderId = `ORD-${serial}`
    const center = entry % 3 === 0 ? 'YIN' : 'ICN'
    const sku = center === 'ICN' ? 'SKU-1001' : 'SKU-1003'
    const quantity = (entry % 5) + 1
    seeds.orders.push({ id: orderId, date, center, customer: '데모 주문', address: center === 'ICN' ? '인천시 중구' : '경기도 용인시', items: [{ sku, quantity }], payment: 'paid', status: 'completed' })
    seeds.outbound.push({ id: `OUT-${serial}`, orderId, center, date, status: 'shipped', shippedAt: date })
    seeds.delivery.push({ id: `SHP-${serial}`, orderId, center, date, due: date, carrier: 'OMNI 택배', tracking: `63201100${serial}`, status: 'delivered' })
    if (entry < Math.max(2, volume - 6)) {
      seeds.inbound.push({ id: `IN-${serial}`, date, center, sku, quantity: quantity * 10, good: quantity * 10, bad: 0, supplier: center === 'ICN' ? '온리프 코스메틱' : '모아랩', status: 'completed', stockId: center === 'ICN' ? 'ST-101' : 'ST-103' })
    }
  }
}

const storageKey = 'omni-logistics-demo-v1'
function loadDemo() {
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey))
    if (saved && Object.keys(seeds).every((key) => key === 'returns' || Array.isArray(saved[key]))) {
      return { ...saved, returns: Array.isArray(saved.returns) ? saved.returns : [] }
    }
  } catch {
    // A fresh demo is available when browser storage is disabled or unreadable.
  }
  return seeds
}

export const logistics = reactive(loadDemo())
export const demoSession = reactive({ active: sessionStorage.getItem('omni-demo-signed-out') !== '1' })

watch(logistics, (value) => {
  localStorage.setItem(storageKey, JSON.stringify(value))
})

export function setDemoSession(active) {
  sessionStorage.setItem('omni-demo-signed-out', active ? '0' : '1')
  demoSession.active = active
}

export const statusLabels = {
  active: '운영 중', inactive: '운영 중지', requested: '대기', inspecting: '검수 중', completed: '완료',
  pending: '배정 대기', confirmed: '주문 확정', canceled: '취소', failed: '실패', paid: '결제 완료',
  picking: '피킹 중', picked: '피킹 완료', packed: '패킹 완료', shipped: '출고 완료',
  ready: '배송 준비', in_transit: '배송 중', delivered: '배송 완료',
  return_requested: '회수 대기', collecting: '회수 접수', collected: '수거 완료', received: '센터 도착',
  return_inspecting: '검수 중', return_completed: '반품 검수 완료',
}

export const productName = (sku) => logistics.products.find((product) => product.id === sku)?.name ?? sku
export const centerName = (id) => logistics.centers.find((center) => center.id === id)?.name ?? '미배정'
export const unavailable = (stock) => stock.defective + (stock.quarantined ?? 0)
export const available = (stock) => stock.expires < dateOffset() ? 0 : stock.actual - stock.reserved - unavailable(stock)
export const orderById = (id) => logistics.orders.find((order) => order.id === id)
export const inventoryById = (id) => logistics.inventory.find((stock) => stock.id === id)

export function isLowStock(stock) {
  const centerSku = logistics.inventory.filter((item) => item.center === stock.center && item.sku === stock.sku)
  const availableTotal = centerSku.reduce((total, item) => total + available(item), 0)
  return availableTotal < (logistics.products.find((item) => item.id === stock.sku)?.safety ?? 0)
}

function requireRule(condition, message) {
  if (!condition) throw new Error(message)
}

function recordEvent(section, recordId, action, note = '') {
  logistics.history.unshift({ id: crypto.randomUUID(), section, recordId, action, note, timestamp: new Date().toISOString(), actor: '데모 관리자' })
}

function nextId(section, prefix) {
  const highest = Math.max(0, ...logistics[section].map(({ id }) => Number(id.split('-').at(-1)) || 0))
  return `${prefix}-${String(highest + 1).padStart(4, '0')}`
}

function isCenterLocation(center, locationId) {
  return logistics.locations.some((location) => location.id === locationId && location.center === center)
}

function getOrCreateStock({ sku, center, location, lot, manufactured, expires }) {
  const existing = logistics.inventory.find((item) => item.sku === sku && item.lot === lot && item.center === center && item.location === location)
  if (existing) return existing
  logistics.inventory.unshift({
    id: nextId('inventory', 'ST'), sku, center, location, lot, manufactured, expires,
    actual: 0, reserved: 0, defective: 0, quarantined: 0,
  })
  return logistics.inventory[0]
}

export function saveMaster(section, values, record) {
  const id = record?.id ?? values.id.trim().toUpperCase()
  requireRule(id, '관리 코드를 입력하세요.')
  requireRule(record || !logistics[section].some((item) => item.id === id), '이미 사용 중인 코드입니다.')
  if (section === 'products') {
    requireRule(!logistics.products.some((item) => item.id !== id && item.barcode === values.barcode), '이미 사용 중인 바코드입니다.')
  }
  if (section === 'locations') {
    requireRule(!logistics.locations.some((item) => item.id !== id && item.center === values.center && item.zone === values.zone && item.rack === values.rack && item.shelf === values.shelf), '센터에 이미 등록된 위치입니다.')
  }
  if (record) Object.assign(record, values, { id })
  else logistics[section].unshift({ ...values, id })
  recordEvent(section, id, record ? '정보 수정' : '신규 등록')
}

export function requestInbound(values) {
  requireRule(logistics.centers.some((center) => center.id === values.center && center.status === 'active'), '운영 중인 센터를 선택하세요.')
  const id = nextId('inbound', 'IN')
  logistics.inbound.unshift({ ...values, id, status: 'requested' })
  recordEvent('inbound', id, '입고 요청')
}

export function inspectInbound(record, { good, bad }) {
  requireRule(record.status === 'requested' || record.status === 'inspecting', '검수할 수 없는 입고 건입니다.')
  requireRule(good + bad > 0, '검수 수량은 1개 이상이어야 합니다.')
  Object.assign(record, { good, bad, status: 'inspecting' })
  recordEvent('inbound', record.id, '검수 기록', `정상 ${good} · 불량 ${bad} · 예정 대비 ${good + bad - record.quantity}`)
}

export function confirmInbound(record, values) {
  requireRule(record.status === 'inspecting', '검수를 완료한 입고 건만 확정할 수 있습니다.')
  requireRule(isCenterLocation(record.center, values.location), '센터의 보관 위치를 선택하세요.')
  requireRule(values.manufactured <= dateOffset() && values.manufactured < values.expires, '제조일과 사용기한을 확인하세요.')
  const lot = logistics.inventory.find((stock) => stock.sku === record.sku && stock.lot === values.lot)
  requireRule(!lot || (lot.manufactured === values.manufactured && lot.expires === values.expires), '기존 LOT의 제조일 또는 사용기한과 일치하지 않습니다.')
  const stock = getOrCreateStock({ ...values, sku: record.sku, center: record.center })
  const before = stock.actual
  stock.actual += record.good + record.bad
  stock.defective += record.bad
  Object.assign(record, { status: 'completed', stockId: stock.id, completedAt: dateOffset() })
  recordEvent('inventory', stock.id, '입고 반영', `${before} → ${stock.actual} · ${record.id}`)
  recordEvent('inbound', record.id, '입고 확정', `${stock.lot} · ${stock.location}`)
}

export function adjustInventory(stock, { actual, reason }) {
  requireRule(actual >= stock.reserved + unavailable(stock), '실재고는 예약·불량·격리 수량의 합보다 작을 수 없습니다.')
  requireRule(actual !== stock.actual, '현재 실재고와 다른 수량을 입력하세요.')
  const previous = stock.actual
  stock.actual = actual
  recordEvent('inventory', stock.id, '재고 조정', `${previous} → ${actual} · ${reason}`)
}

export function disposableQuantity(stock) {
  return stock.expires < dateOffset() ? stock.actual - stock.reserved : unavailable(stock)
}

export function disposeInventory(stock, { quantity, reason }) {
  const limit = disposableQuantity(stock)
  requireRule(Number.isSafeInteger(quantity) && quantity > 0 && quantity <= limit, `폐기 가능한 수량은 최대 ${limit}개입니다.`)
  requireRule(reason?.trim(), '폐기 사유를 입력하세요.')

  const before = stock.actual
  const defective = Math.min(stock.defective, quantity)
  const quarantined = Math.min(stock.quarantined ?? 0, quantity - defective)
  stock.actual -= quantity
  stock.defective -= defective
  stock.quarantined = (stock.quarantined ?? 0) - quarantined
  recordEvent('inventory', stock.id, '재고 폐기', `−${quantity}개 · 실재고 ${before} → ${stock.actual} · ${reason.trim()}`)
}

export function assignOrder(order, { center }) {
  requireRule(order.status === 'pending' && order.payment === 'paid', '결제가 완료된 배정 대기 주문만 처리할 수 있습니다.')
  requireRule(logistics.centers.some((item) => item.id === center && item.status === 'active'), '운영 중인 센터를 선택하세요.')
  const allocations = []
  for (const { sku, quantity } of order.items) {
    let needed = quantity
    const stocks = logistics.inventory.filter((stock) => stock.center === center && stock.sku === sku && available(stock) > 0)
      .sort((first, second) => first.expires.localeCompare(second.expires))
    for (const stock of stocks) {
      const alreadyAllocated = allocations.filter(({ stockId }) => stockId === stock.id).reduce((total, entry) => total + entry.quantity, 0)
      const allocated = Math.min(needed, available(stock) - alreadyAllocated)
      if (allocated > 0) allocations.push({ stockId: stock.id, quantity: allocated })
      needed -= allocated
      if (needed === 0) break
    }
    requireRule(needed === 0, `${productName(sku)}의 가용재고가 부족합니다.`)
  }
  for (const { stockId, quantity } of allocations) {
    inventoryById(stockId).reserved += quantity
    recordEvent('inventory', stockId, '재고 예약', `+${quantity} · ${order.id}`)
  }
  Object.assign(order, { center, allocations, status: 'confirmed' })
  recordEvent('orders', order.id, '센터 배정 및 재고 예약', centerName(center))
}

export function requestOutbound(order) {
  requireRule(order.status === 'confirmed' && order.payment === 'paid' && order.allocations?.length, '센터 배정과 재고 예약을 완료하세요.')
  requireRule(!logistics.outbound.some((item) => item.orderId === order.id), '이미 출고 작업이 등록되어 있습니다.')
  const id = nextId('outbound', 'OUT')
  logistics.outbound.unshift({ id, orderId: order.id, center: order.center, date: dateOffset(), status: 'requested' })
  recordEvent('outbound', id, '출고 요청', order.id)
  recordEvent('orders', order.id, '출고 요청', id)
}

export function cancelOrder(order) {
  requireRule(['pending', 'confirmed'].includes(order.status), '취소 가능한 주문이 아닙니다.')
  const task = logistics.outbound.find((item) => item.orderId === order.id)
  requireRule(!task || task.status === 'requested', '출고 작업이 시작되어 취소할 수 없습니다.')
  for (const { stockId, quantity } of order.allocations ?? []) {
    inventoryById(stockId).reserved -= quantity
    recordEvent('inventory', stockId, '예약 해제', `−${quantity} · ${order.id}`)
  }
  if (task) {
    task.status = 'canceled'
    recordEvent('outbound', task.id, '출고 취소', order.id)
  }
  Object.assign(order, { status: 'canceled', payment: 'canceled', allocations: [] })
  recordEvent('orders', order.id, '주문 취소 및 예약 해제')
}

export function advanceOutbound(task, { quantity } = {}) {
  const order = orderById(task.orderId)
  const expected = order.items.reduce((total, item) => total + item.quantity, 0)
  const transitions = {
    requested: ['picking', '피킹 시작'], picking: ['picked', '피킹 완료'],
    picked: ['packed', '패킹 및 검수 완료'], packed: ['shipped', '출고 확정'],
  }
  const next = transitions[task.status]
  requireRule(next && order.status === 'confirmed', '처리할 수 없는 출고 작업입니다.')
  const allocations = order.allocations.map((entry) => ({ ...entry, stock: inventoryById(entry.stockId) }))
  requireRule(allocations.every(({ stock, quantity }) => stock && stock.expires >= dateOffset() && stock.reserved >= quantity && stock.actual - unavailable(stock) >= stock.reserved), '예약 LOT의 사용기한과 재고를 확인하세요.')
  if (task.status === 'picked') {
    requireRule(quantity === expected, `검수 수량이 주문 수량(${expected}개)과 일치해야 합니다.`)
    task.inspected = quantity
  }
  if (task.status === 'packed') {
    requireRule(task.inspected === expected, '패킹 검수를 완료하세요.')
    for (const { stock, quantity } of allocations) {
      stock.actual -= quantity
      stock.reserved -= quantity
      recordEvent('inventory', stock.id, '출고 차감', `−${quantity} · ${task.id}`)
    }
    task.shippedAt = dateOffset()
  }
  task.status = next[0]
  recordEvent('outbound', task.id, next[1])
}

export function registerDelivery(task, values) {
  requireRule(task.status === 'shipped', '출고 확정 후 송장을 등록할 수 있습니다.')
  requireRule(!logistics.delivery.some((item) => item.orderId === task.orderId || item.tracking === values.tracking), '주문 또는 송장이 이미 등록되어 있습니다.')
  requireRule(values.due >= dateOffset(), '배송 예정일은 오늘 이후로 입력하세요.')
  const id = nextId('delivery', 'SHP')
  logistics.delivery.unshift({ ...values, id, orderId: task.orderId, center: task.center, date: dateOffset(), status: 'ready' })
  recordEvent('delivery', id, '송장 등록', values.tracking)
}

export function advanceDelivery(record) {
  requireRule(record.status === 'ready' || record.status === 'in_transit', '변경할 수 없는 배송 상태입니다.')
  record.status = record.status === 'ready' ? 'in_transit' : 'delivered'
  if (record.status === 'delivered') orderById(record.orderId).status = 'completed'
  recordEvent('delivery', record.id, statusLabels[record.status])
}

export function remainingReturnQuantity(orderId, sku) {
  const ordered = (orderById(orderId)?.items ?? []).reduce((total, item) => total + (item.sku === sku ? item.quantity : 0), 0)
  const requested = logistics.returns.filter((item) => item.orderId === orderId && item.sku === sku)
    .reduce((total, item) => total + item.quantity, 0)
  return Math.max(0, ordered - requested)
}

export function requestReturn({ orderId, sku, quantity, reason, pickupAddress }) {
  const order = orderById(orderId)
  const shipment = logistics.delivery.find((item) => item.orderId === orderId && item.status === 'delivered')
  requireRule(shipment && order?.status === 'completed', '배송 완료 주문만 반품을 접수할 수 있습니다.')
  const limit = remainingReturnQuantity(orderId, sku)
  requireRule(Number.isSafeInteger(quantity) && quantity > 0 && quantity <= limit, `접수 가능한 반품 수량은 최대 ${limit}개입니다.`)
  requireRule(reason?.trim() && pickupAddress?.trim(), '반품 사유와 회수지를 입력하세요.')
  const id = nextId('returns', 'RET')
  logistics.returns.unshift({
    id, orderId, sku, quantity, reason: reason.trim(), pickupAddress: pickupAddress.trim(),
    center: shipment.center, date: dateOffset(), status: 'return_requested', inspections: [],
  })
  recordEvent('returns', id, '반품 등록', `${orderId} · ${sku} · ${quantity}개`)
  return id
}

export function scheduleReturnPickup(record, { carrier, tracking }) {
  requireRule(record.status === 'return_requested', '회수 대기 상태에서 회수 정보를 등록할 수 있습니다.')
  requireRule(carrier?.trim() && tracking?.trim(), '회수 택배사와 운송장을 입력하세요.')
  requireRule(!logistics.returns.some((item) => item.carrier === carrier.trim() && item.tracking === tracking.trim()), '이미 등록된 회수 운송장입니다.')
  Object.assign(record, { carrier: carrier.trim(), tracking: tracking.trim(), status: 'collecting' })
  recordEvent('returns', record.id, '회수 접수', `${record.carrier} · ${record.tracking}`)
}

export function advanceReturnCollection(record) {
  const next = { collecting: 'collected', collected: 'received' }[record.status]
  requireRule(next, '회수 상태를 변경할 수 없습니다.')
  record.status = next
  recordEvent('returns', record.id, statusLabels[next], next === 'received' ? centerName(record.center) : '')
}

export function remainingInspectionQuantity(record) {
  return record.quantity - record.inspections.reduce((total, item) => total + item.restock + item.quarantine + item.discard, 0)
}

export function returnLotOptions(record) {
  const order = orderById(record.orderId)
  const allocated = order.allocations ?? []
  const lots = new Map()
  for (const stock of logistics.inventory.filter((item) => item.sku === record.sku)) {
    if (!lots.has(stock.lot)) lots.set(stock.lot, { stock, remaining: allocated.length ? 0 : Infinity })
  }
  for (const { stockId, quantity } of allocated) {
    const stock = inventoryById(stockId)
    if (stock?.sku === record.sku) lots.get(stock.lot).remaining += quantity
  }
  for (const previous of logistics.returns.filter((item) => item.orderId === record.orderId && item.sku === record.sku)) {
    for (const { lot, restock, quarantine, discard } of previous.inspections) {
      const option = lots.get(lot)
      if (option) option.remaining -= restock + quarantine + discard
    }
  }
  return [...lots.values()].filter(({ remaining }) => remaining > 0)
}

export function inspectReturn(record, { lot, location, restock, quarantine, discard, note }) {
  requireRule(['received', 'return_inspecting'].includes(record.status), '센터에 도착한 반품만 검수할 수 있습니다.')
  requireRule([restock, quarantine, discard].every((quantity) => Number.isSafeInteger(quantity) && quantity >= 0), '검수 수량을 0 이상의 정수로 입력하세요.')
  const inspected = restock + quarantine + discard
  const remaining = remainingInspectionQuantity(record)
  requireRule(inspected > 0 && inspected <= remaining, `검수할 수 있는 수량은 최대 ${remaining}개입니다.`)
  const lotOption = returnLotOptions(record).find((item) => item.stock.lot === lot)
  requireRule(lotOption && inspected <= lotOption.remaining, '출고된 LOT와 해당 LOT의 검수 가능 수량을 확인하세요.')
  requireRule(!restock || lotOption.stock.expires >= dateOffset(), '사용기한이 지난 LOT는 격리 또는 폐기로 처리하세요.')
  requireRule(!discard || note?.trim(), '반품 폐기 사유를 입력하세요.')

  const putaway = restock + quarantine
  if (putaway) {
    requireRule(isCenterLocation(record.center, location), '반품 센터의 보관 위치를 선택하세요.')
    const stock = getOrCreateStock({ ...lotOption.stock, center: record.center, location })
    const before = stock.actual
    stock.actual += putaway
    stock.quarantined = (stock.quarantined ?? 0) + quarantine
    recordEvent('inventory', stock.id, '반품 재고 반영', `${record.id} · 실재고 ${before} → ${stock.actual} · 재입고 ${restock}개 · 격리 ${quarantine}개`)
  }
  record.inspections.push({ lot, location: putaway ? location : '', restock, quarantine, discard, note: note?.trim() ?? '' })
  record.status = inspected === remaining ? 'return_completed' : 'return_inspecting'
  const detail = `${lot} · 재입고 ${restock}개 · 격리 ${quarantine}개 · 폐기 ${discard}개`
  recordEvent('returns', record.id, record.status === 'return_completed' ? '반품 검수 완료' : '반품 부분 검수', [detail, note?.trim()].filter(Boolean).join(' · '))
}
