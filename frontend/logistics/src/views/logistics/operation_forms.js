import {
  adjustInventory, advanceOutbound, assignOrder, confirmInbound, dateOffset, disposableQuantity,
  disposeInventory, inspectInbound, inspectReturn, logistics, orderById, productName, registerDelivery,
  remainingInspectionQuantity, remainingReturnQuantity, requestInbound, requestReturn, returnLotOptions,
  saveMaster, scheduleReturnPickup, unavailable,
} from '../../stores/logistics.js'

const field = (key, label, type = 'text', options) => ({ key, label, type, options })
const number = (key, label) => field(key, label, 'number')
const date = (key, label) => field(key, label, 'date')
const select = (key, label, options) => field(key, label, 'select', options)
const centerOptions = (active = false) => logistics.centers.filter((item) => !active || item.status === 'active').map(({ id, name }) => [id, name])
const code = field('id', '관리 코드')
const name = field('name', '이름')
const statuses = [['active', '사용'], ['inactive', '중지']]

const masterFields = {
  products: [code, field('name', '상품명'), field('brand', '브랜드'), field('category', '카테고리'), field('option', 'SKU 옵션'), number('price', '판매가 (원)'), field('supplier', '공급처'), field('barcode', '바코드'), number('safety', '안전재고'), select('status', '판매 상태', statuses)],
  centers: [code, name, field('address', '센터 위치'), select('status', '운영 상태', statuses)],
}

export function masterForm(section, title, record) {
  const fields = section === 'locations'
    ? [code, select('center', '물류센터', centerOptions()), field('zone', '구역'), field('rack', '랙'), field('shelf', '선반')]
    : masterFields[section]
  const locked = section === 'locations' ? ['id', 'center'] : ['id']
  return {
    title,
    fields: record ? fields.filter(({ key }) => !locked.includes(key)) : fields,
    values: record ?? { status: 'active' },
    run: (values) => saveMaster(section, values, record),
  }
}

export function inboundForm() {
  return {
    title: '입고 요청',
    fields: [select('sku', '상품 SKU', logistics.products.map(({ id, name }) => [id, `${id} · ${name}`])), select('center', '물류센터', centerOptions(true)), field('supplier', '공급처'), { ...number('quantity', '예정 수량'), min: 1 }, date('date', '입고 예정일')],
    values: { date: dateOffset() },
    run: requestInbound,
  }
}

export function inspectForm(record) {
  return { title: '입고 검수', description: `입고 예정 수량은 ${record.quantity}개입니다.`, fields: [number('good', '정상 수량'), number('bad', '불량 수량')], values: { good: record.good ?? record.quantity, bad: record.bad ?? 0 }, run: (values) => inspectInbound(record, values) }
}

export function putawayForm(record) {
  const positions = logistics.locations.filter((item) => item.center === record.center).map(({ id }) => [id, id])
  return { title: '입고 확정 및 적치', description: '검수한 수량을 선택한 위치의 재고에 반영합니다.', fields: [field('lot', '제조번호 (LOT)'), select('location', '보관 위치', positions), date('manufactured', '제조일'), date('expires', '사용기한')], values: {}, run: (values) => confirmInbound(record, values) }
}

export function adjustmentForm(record) {
  return { title: '재고 조정', fields: [{ ...number('actual', '조정 후 실재고'), min: record.reserved + unavailable(record) }, field('reason', '조정 사유', 'textarea')], values: { actual: record.actual }, run: (values) => adjustInventory(record, values) }
}

export function disposalForm(record) {
  const limit = disposableQuantity(record)
  return {
    title: '재고 폐기',
    description: `${record.lot} · 폐기 가능 ${limit}개. 확정한 수량은 실재고에서 차감됩니다.`,
    fields: [{ ...number('quantity', '폐기 수량'), min: 1, max: limit }, field('reason', '폐기 사유', 'textarea')],
    values: { reason: record.expires < dateOffset() ? '사용기한 경과' : '' },
    run: (values) => disposeInventory(record, values),
  }
}

export function assignmentForm(record) {
  return { title: '출고 센터 배정', description: `배송 지역 ${record.address} · 사용기한이 가까운 가용 LOT부터 예약합니다.`, fields: [select('center', '물류센터', centerOptions(true))], values: {}, run: (values) => assignOrder(record, values) }
}

export function packingForm(record, expected) {
  return { title: '패킹 및 검수', description: `주문 수량 ${expected}개와 검수 수량을 비교합니다.`, fields: [number('quantity', '실제 검수 수량')], values: {}, run: (values) => advanceOutbound(record, values) }
}

export function trackingForm(record) {
  return { title: '송장 및 배송 정보 등록', fields: [field('carrier', '모의 택배사'), field('tracking', '송장번호'), date('due', '배송 예정일')], values: { carrier: 'OMNI 택배', due: dateOffset(1) }, run: (values) => registerDelivery(record, values) }
}

export function returnForm() {
  const shipments = logistics.delivery.filter(({ status, orderId }) => status === 'delivered' && orderById(orderId)?.items.some(({ sku }) => remainingReturnQuantity(orderId, sku) > 0))
  const options = (values) => {
    const skus = new Set(orderById(values.orderId)?.items.map(({ sku }) => sku))
    return [...skus].map((sku) => ({ sku, remaining: remainingReturnQuantity(values.orderId, sku) }))
      .filter(({ remaining }) => remaining > 0)
      .map(({ sku, remaining }) => [sku, `${productName(sku)} · ${remaining}개 접수 가능`])
  }
  return {
    title: '반품 등록',
    description: shipments.length ? '배송이 완료된 주문의 상품별 회수 요청을 등록합니다.' : '반품을 등록할 수 있는 배송 완료 주문이 없습니다.',
    fields: [
      {
        ...select('orderId', '배송 완료 주문', shipments.map(({ orderId }) => [orderId, `${orderId} · ${orderById(orderId).customer}`])),
        onChange: (values) => {
          values.sku = ''
          values.pickupAddress = orderById(values.orderId)?.address ?? ''
        },
      },
      select('sku', '반품 상품', options),
      { ...number('quantity', '반품 수량'), min: 1 },
      field('pickupAddress', '회수지'),
      field('reason', '반품 사유', 'textarea'),
    ],
    values: {}, run: requestReturn,
  }
}

export function returnPickupForm(record) {
  return {
    title: '회수 접수', description: `회수지 ${record.pickupAddress}`,
    fields: [field('carrier', '모의 택배사'), field('tracking', '회수 운송장')],
    values: { carrier: 'OMNI 택배' }, run: (values) => scheduleReturnPickup(record, values),
  }
}

export function returnInspectionForm(record) {
  const remaining = remainingInspectionQuantity(record)
  const lots = returnLotOptions(record).map(({ stock, remaining: capacity }) => [
    stock.lot, `${stock.lot} · 사용기한 ${stock.expires} · 최대 ${Math.min(capacity, remaining)}개`,
  ])
  const locations = logistics.locations.filter((item) => item.center === record.center).map(({ id }) => [id, id])
  return {
    title: '반품 검수',
    description: `검수 대기 ${remaining}개. 한 LOT씩 확인하고 재입고, 격리, 폐기 수량을 입력합니다.`,
    fields: [
      select('lot', '확인한 LOT', lots),
      { ...select('location', '보관 위치 (재입고·격리 시)', locations), optional: true },
      { ...number('restock', '재입고 수량'), max: remaining },
      { ...number('quarantine', '격리 수량'), max: remaining },
      { ...number('discard', '폐기 수량'), max: remaining },
      { ...field('note', '검수 메모 (폐기 시 사유 필수)', 'textarea'), optional: true },
    ],
    values: { lot: lots.length === 1 ? lots[0][0] : '', restock: 0, quarantine: 0, discard: 0 },
    run: (values) => inspectReturn(record, values),
  }
}
