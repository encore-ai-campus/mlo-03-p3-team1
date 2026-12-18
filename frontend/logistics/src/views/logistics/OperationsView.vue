<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppIcon from '../../components/common/AppIcon.vue'
import StatusBadge from '../../components/common/StatusBadge.vue'
import {
  advanceDelivery, advanceOutbound, advanceReturnCollection, available, cancelOrder, centerName,
  dateOffset, disposableQuantity, inventoryById, isLowStock, logistics, orderById, productName,
  remainingInspectionQuantity, requestOutbound, statusLabels,
} from '../../stores/logistics.js'
import {
  adjustmentForm, assignmentForm, disposalForm, inboundForm, inspectForm, masterForm, packingForm,
  putawayForm, returnForm, returnInspectionForm, returnPickupForm, trackingForm,
} from './operation_forms.js'
import { locationColumns, quantity, sections } from './sections.js'

const props = defineProps({ section: { type: String, required: true } })
const route = useRoute()
const router = useRouter()
const config = computed(() => sections[props.section])
const tab = ref('list')
const search = ref('')
const center = ref(typeof route.query.center === 'string' ? route.query.center : '')
const status = ref(typeof route.query.status === 'string' ? route.query.status : '')
const dateFrom = ref(typeof route.query.from === 'string' ? route.query.from : '')
const dateTo = ref(typeof route.query.to === 'string' ? route.query.to : '')
const page = ref(1)
const pageSize = 12
const inventoryFilter = computed(() => route.query.filter ?? '')
const area = computed(() => props.section === 'centers' && tab.value === 'locations' ? 'locations' : props.section)
const columns = computed(() => area.value === 'locations' ? locationColumns : config.value.columns)
const hasHistory = computed(() => ['inbound', 'inventory', 'outbound', 'delivery', 'returns'].includes(area.value))
const hasCenter = computed(() => !['products', 'centers'].includes(area.value))
const statuses = computed(() => [...new Set(logistics[area.value].map((item) => item.status).filter(Boolean))])
const hasDates = computed(() => ['inbound', 'orders', 'outbound', 'delivery', 'returns'].includes(area.value) || tab.value === 'history')
const selected = computed(() => logistics[area.value].find((record) => record.id === route.query.record))
const dialog = ref(null)
const detailPanel = ref(null)
const form = ref(null)
const inputs = ref({})
const error = ref('')
const notice = ref('')

const textMatch = (value, term) => String(value ?? '').toLocaleLowerCase().includes(term)
const showStatus = (value, key) => area.value === 'products' && key === 'status' ? (value === 'active' ? '판매 중' : '판매 중지') : statusLabels[value]
const cell = (record, key) => typeof key === 'function' ? key(record) : record[key]

function matchesRecord(record, term) {
  return [record.id, record.sku, record.lot, record.location, record.orderId, inventoryById(record.stockId)?.lot,
    ...columns.value.map(([, key]) => cell(record, key)), ...(record.items ?? []).flatMap(({ sku }) => [sku, productName(sku)]),
  ].some((value) => textMatch(value, term))
}

const results = computed(() => {
  const term = search.value.trim().toLocaleLowerCase()
  if (tab.value === 'history') {
    return logistics.history.filter((event) => {
      if (event.section !== area.value) return false
      const record = logistics[area.value].find((item) => item.id === event.recordId)
      return record && (!center.value || record.center === center.value)
        && (!status.value || record.status === status.value)
        && (!dateFrom.value || event.timestamp.slice(0, 10) >= dateFrom.value)
        && (!dateTo.value || event.timestamp.slice(0, 10) <= dateTo.value)
        && (matchesRecord(record, term) || [event.recordId, event.action, event.note, event.actor].some((value) => textMatch(value, term)))
    })
  }
  return logistics[area.value].filter((record) => {
    if (center.value && record.center !== center.value) return false
    if (status.value && record.status !== status.value) return false
    const recordDate = route.query.status === 'completed' && area.value === 'inbound'
      ? record.completedAt ?? record.date
      : route.query.status === 'shipped' && area.value === 'outbound' ? record.shippedAt : record.date
    if (dateFrom.value && recordDate < dateFrom.value) return false
    if (dateTo.value && recordDate > dateTo.value) return false
    if (area.value === 'inventory') {
      if (inventoryFilter.value === 'low' && !isLowStock(record)) return false
      if (inventoryFilter.value === 'expiring' && (record.expires < dateOffset() || record.expires > dateOffset(30))) return false
      if (inventoryFilter.value === 'expired' && record.expires >= dateOffset()) return false
    }
    return matchesRecord(record, term)
  })
})
const pageCount = computed(() => Math.max(1, Math.ceil(results.value.length / pageSize)))
const pageRows = computed(() => results.value.slice((page.value - 1) * pageSize, page.value * pageSize))
const detailHistory = computed(() => logistics.history.filter((event) => event.section === area.value && event.recordId === selected.value?.id))
const relatedOrder = computed(() => selected.value?.orderId ? orderById(selected.value.orderId) : area.value === 'orders' ? selected.value : null)
const linkedStock = computed(() => inventoryById(selected.value?.stockId))

function chooseTab(value) {
  tab.value = value
  search.value = ''
  center.value = ''
  status.value = ''
  dateFrom.value = ''
  dateTo.value = ''
  router.replace({ query: {} })
}

function showRecord(id) {
  router.replace({ query: { ...route.query, record: id } })
}

function hideRecord() {
  const { record, ...query } = route.query
  router.replace({ query })
}

const formatTime = (value) => new Intl.DateTimeFormat('ko-KR', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))

function begin(operation) {
  form.value = operation
  inputs.value = Object.fromEntries(operation.fields.map(({ key }) => [key, operation.values[key] ?? '']))
  error.value = ''
  notice.value = ''
  nextTick(() => { if (!dialog.value.open) dialog.value.showModal() })
}

function approve(title, description, run) {
  begin({ title, description, fields: [], values: {}, run })
}

function fieldOptions(field) {
  return typeof field.options === 'function' ? field.options(inputs.value) : field.options
}

function submit() {
  const values = {}
  try {
    for (const { key, label, type, optional } of form.value.fields) {
      const value = String(inputs.value[key] ?? '').trim()
      if (!value && !optional) throw new Error(`${label} 항목을 입력하세요.`)
      values[key] = type === 'number' ? Number(value) : value
    }
    const recordId = form.value.run(values)
    notice.value = `${form.value.title} 작업이 반영되었습니다.`
    dialog.value.close()
    if (area.value === 'returns' && recordId) showRecord(recordId)
  } catch (reason) {
    error.value = reason.message
  }
}

const createTitle = computed(() => tab.value === 'history' ? '' : area.value === 'locations' ? '보관 위치 등록' : config.value.create)

function openCreate() {
  if (area.value === 'inbound') begin(inboundForm())
  else if (area.value === 'returns') begin(returnForm())
  else begin(masterForm(area.value, createTitle.value))
}

const detailTitle = computed(() => selected.value?.name ?? (area.value === 'inventory' && selected.value ? productName(selected.value.sku) : selected.value?.id))
const detailActions = computed(() => {
  const record = selected.value
  if (!record) return []
  if (['products', 'centers', 'locations'].includes(area.value)) return [['정보 수정', () => begin(masterForm(area.value, '정보 수정', record))]]
  if (area.value === 'inventory') {
    return [
      ['재고 조정', () => begin(adjustmentForm(record))],
      ['재고 폐기', () => begin(disposalForm(record)), disposableQuantity(record) === 0],
    ]
  }
  if (area.value === 'inbound') {
    if (record.status === 'requested') return [['입고 검수', () => begin(inspectForm(record))]]
    if (record.status === 'inspecting') return [['입고 확정', () => begin(putawayForm(record))], ['검수 수정', () => begin(inspectForm(record))]]
  }
  if (area.value === 'orders') {
    const actions = []
    const outbound = logistics.outbound.find((item) => item.orderId === record.id)
    if (record.status === 'pending' && record.payment === 'paid') actions.push(['센터 배정', () => begin(assignmentForm(record))])
    if (record.status === 'confirmed' && !outbound) actions.push(['출고 요청', () => approve('출고 요청', `${record.id}의 출고 작업을 만듭니다.`, () => requestOutbound(record))])
    if (['pending', 'confirmed'].includes(record.status) && (!outbound || outbound.status === 'requested')) actions.push(['주문 취소', () => approve('주문 취소', `${record.id}의 주문을 취소하고 예약재고를 해제합니다.`, () => cancelOrder(record))])
    return actions
  }
  if (area.value === 'outbound') {
    const titles = { requested: '피킹 시작', picking: '피킹 완료', packed: '출고 확정' }
    if (titles[record.status]) return [[titles[record.status], () => approve(titles[record.status], `${record.id} 작업의 상태를 변경합니다.`, () => advanceOutbound(record))]]
    if (record.status === 'picked') return [['패킹 및 검수', () => begin(packingForm(record, relatedOrder.value.items.reduce((sum, item) => sum + item.quantity, 0)))]]
    if (record.status === 'shipped' && !logistics.delivery.some((item) => item.orderId === record.orderId)) return [['송장 등록', () => begin(trackingForm(record))]]
  }
  if (area.value === 'delivery' && ['ready', 'in_transit'].includes(record.status)) {
    const title = record.status === 'ready' ? '배송 시작' : '배송 완료'
    return [[title, () => approve(title, `${record.tracking}의 배송 상태를 변경합니다.`, () => advanceDelivery(record))]]
  }
  if (area.value === 'returns') {
    if (record.status === 'return_requested') return [['회수 접수', () => begin(returnPickupForm(record))]]
    if (record.status === 'collecting') return [['수거 완료', () => approve('수거 완료', `${record.tracking} 회수품이 수거되었음을 기록합니다.`, () => advanceReturnCollection(record))]]
    if (record.status === 'collected') return [['센터 도착', () => approve('센터 도착', `${centerName(record.center)}에 도착한 반품을 검수 대기로 전환합니다.`, () => advanceReturnCollection(record))]]
    if (['received', 'return_inspecting'].includes(record.status)) return [['반품 검수', () => begin(returnInspectionForm(record))]]
  }
  return []
})

const extraDetails = computed(() => {
  const record = selected.value
  if (!record) return []
  if (area.value === 'products') return [['SKU 옵션', record.option], ['바코드', record.barcode], ['공급처', record.supplier]]
  if (area.value === 'inventory') return [['SKU', record.sku], ['제조일', record.manufactured], ['비가용재고', record.actual - record.reserved - available(record)], ['폐기 가능', disposableQuantity(record)]]
  if (area.value === 'inbound') return [
    ['정상 수량', record.good], ['불량 수량', record.bad],
    ['예정 대비 차이', record.good === undefined ? undefined : record.good + record.bad - record.quantity],
    ['LOT', linkedStock.value?.lot], ['적치 위치', linkedStock.value?.location],
  ]
  if (area.value === 'outbound') return [['검수 수량', record.inspected]]
  if (area.value === 'returns') return [
    ['SKU', record.sku], ['회수지', record.pickupAddress], ['반품 사유', record.reason],
    ['회수 택배사', record.carrier], ['미검수 수량', remainingInspectionQuantity(record)],
  ]
  return []
})

watch([search, center, status, dateFrom, dateTo, tab, inventoryFilter], () => { page.value = 1 })
watch(pageCount, (count) => { if (page.value > count) page.value = count })
watch(() => route.query.record, (id) => {
  if (id && props.section === 'centers' && logistics.centers.some((item) => item.id === id)) tab.value = 'list'
}, { immediate: true })
watch(() => selected.value?.id, async (id) => {
  if (!id) return
  await nextTick()
  detailPanel.value?.focus({ preventScroll: true })
  detailPanel.value?.scrollIntoView({ block: 'nearest' })
}, { immediate: true })
</script>

<template>
  <section :aria-label="config.title">
    <div class="page-heading">
      <div><h1>{{ config.title }}</h1><p class="page-description">{{ config.description }}</p></div>
      <button v-if="createTitle" type="button" class="button primary" @click="openCreate"><AppIcon name="plus" />{{ createTitle }}</button>
    </div>

    <div v-if="hasHistory || section === 'centers'" class="tabs" aria-label="보기 선택">
      <button :class="{ active: tab === 'list' }" :aria-pressed="tab === 'list'" @click="chooseTab('list')">{{ section === 'centers' ? '물류센터' : '업무 목록' }}</button>
      <button v-if="section === 'centers'" :class="{ active: tab === 'locations' }" :aria-pressed="tab === 'locations'" @click="chooseTab('locations')">보관 위치</button>
      <button v-if="hasHistory" :class="{ active: tab === 'history' }" :aria-pressed="tab === 'history'" @click="chooseTab('history')">변경 이력</button>
    </div>

    <p v-if="notice" class="success-message" role="status">{{ notice }}</p>
    <div class="card list-card">
      <div class="table-tools">
        <label class="table-search"><AppIcon name="search" /><input v-model="search" :placeholder="tab === 'history' ? '번호, 담당자, 변경 내용 검색' : '상품명 또는 관리번호 검색'" aria-label="목록 검색" /></label>
        <label v-if="hasCenter"><span class="sr-only">센터 필터</span><select v-model="center"><option value="">전체 센터</option><option v-for="item in logistics.centers" :key="item.id" :value="item.id">{{ item.name }}</option></select></label>
        <label v-if="statuses.length"><span class="sr-only">상태 필터</span><select v-model="status"><option value="">전체 상태</option><option v-for="value in statuses" :key="value" :value="value">{{ showStatus(value, 'status') }}</option></select></label>
        <label v-if="area === 'inventory' && tab === 'list'"><span class="sr-only">재고 조건</span><select :value="inventoryFilter" @change="router.replace({ query: { ...route.query, filter: $event.target.value || undefined } })"><option value="">전체 재고</option><option value="low">안전재고 미만</option><option value="expiring">사용기한 30일 이내</option><option value="expired">사용기한 경과</option></select></label>
        <div v-if="hasDates" class="date-range"><input v-model="dateFrom" type="date" aria-label="조회 시작일" :max="dateTo || undefined" /><span>–</span><input v-model="dateTo" type="date" aria-label="조회 종료일" :min="dateFrom || undefined" /></div>
      </div>

      <div class="table-wrap">
        <table v-if="tab === 'history'">
          <thead><tr><th scope="col">발생 시간</th><th scope="col">관리번호</th><th scope="col">작업</th><th scope="col">변경 내용</th><th scope="col">담당자</th></tr></thead>
          <tbody><tr v-for="event in pageRows" :key="event.id"><td>{{ formatTime(event.timestamp) }}</td><td><button class="text-button" @click="showRecord(event.recordId)">{{ event.recordId }}</button></td><td>{{ event.action }}</td><td>{{ event.note || '—' }}</td><td>{{ event.actor }}</td></tr></tbody>
        </table>
        <table v-else>
          <thead><tr><th v-for="[label] in columns" :key="label" scope="col">{{ label }}</th><th scope="col"><span class="sr-only">상세 보기</span></th></tr></thead>
          <tbody>
            <tr v-for="record in pageRows" :key="record.id" :class="{ 'selected-row': selected?.id === record.id }">
              <td v-for="([label, key], index) in columns" :key="label">
                <StatusBadge v-if="['status', 'payment'].includes(key)" :status="record[key]" :label="showStatus(record[key], key)" />
                <button v-else-if="index === 0" class="text-button" @click="showRecord(record.id)">{{ cell(record, key) }}</button>
                <span v-else>{{ cell(record, key) ?? '—' }}</span>
              </td>
              <td><button class="icon-button row-detail" :aria-label="`${record.id} 상세 보기`" @click="showRecord(record.id)"><AppIcon name="chevron" /></button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="!pageRows.length" class="empty-state table-empty">조건에 맞는 {{ tab === 'history' ? '변경 이력이' : '항목이' }} 없습니다.</p>
      <div class="table-footer"><span>총 {{ quantity(results.length) }}건</span><div class="pagination"><button :disabled="page <= 1" @click="page -= 1">이전</button><span>{{ page }} / {{ pageCount }}</span><button :disabled="page >= pageCount" @click="page += 1">다음</button></div></div>
    </div>

    <aside v-if="selected" ref="detailPanel" class="detail-panel card" tabindex="-1" :aria-label="`${detailTitle} 상세 정보`">
      <div class="card-heading"><div><p class="detail-id">{{ selected.id }}</p><h2>{{ detailTitle }}</h2></div><button class="icon-button" aria-label="상세 닫기" @click="hideRecord"><AppIcon name="close" /></button></div>
      <dl class="detail-grid">
        <div v-for="[label, key] in columns" :key="label"><dt>{{ label }}</dt><dd><StatusBadge v-if="['status', 'payment'].includes(key)" :status="selected[key]" :label="showStatus(selected[key], key)" /><template v-else>{{ cell(selected, key) ?? '—' }}</template></dd></div>
        <div v-for="[label, value] in extraDetails" :key="label"><dt>{{ label }}</dt><dd>{{ value ?? '—' }}</dd></div>
      </dl>
      <div v-if="relatedOrder" class="detail-subsection">
        <h3>주문 상품</h3><ul><li v-for="item in relatedOrder.items" :key="item.sku">{{ productName(item.sku) }} <small>{{ item.sku }}</small> <strong>{{ item.quantity }}개</strong></li></ul>
        <template v-if="relatedOrder.allocations?.length"><h3>배정 LOT 및 보관 위치</h3><ul><li v-for="(item, index) in relatedOrder.allocations" :key="`${item.stockId}-${index}`">{{ inventoryById(item.stockId)?.lot }} <small>{{ inventoryById(item.stockId)?.location }}</small><strong>{{ item.quantity }}개</strong></li></ul></template>
      </div>
      <div v-if="area === 'returns' && selected.inspections.length" class="detail-subsection">
        <h3>LOT별 검수 결과</h3>
        <ul><li v-for="(inspection, index) in selected.inspections" :key="index">
          <div>{{ inspection.lot }} <small>{{ inspection.location }}</small><small>{{ inspection.note }}</small></div>
          <strong>재입고 {{ inspection.restock }} · 격리 {{ inspection.quarantine }} · 폐기 {{ inspection.discard }}</strong>
        </li></ul>
      </div>
      <div v-if="detailHistory.length" class="detail-subsection"><h3>작업 이력</h3><ul><li v-for="event in detailHistory" :key="event.id"><div>{{ event.action }}<small>{{ event.note }}</small></div><small>{{ event.actor }} · {{ formatTime(event.timestamp) }}</small></li></ul></div>
      <div v-if="detailActions.length" class="detail-actions"><button v-for="([label, action, disabled], index) in detailActions" :key="label" type="button" class="button" :class="{ primary: index === 0 && label !== '주문 취소' }" :disabled="disabled" @click="action">{{ label }}</button></div>
    </aside>

    <dialog ref="dialog" class="operation-dialog">
      <form v-if="form" @submit.prevent="submit">
        <div class="card-heading"><div><h2>{{ form.title }}</h2><p v-if="form.description">{{ form.description }}</p></div><button type="button" class="icon-button" aria-label="닫기" @click="dialog.close()"><AppIcon name="close" /></button></div>
        <div v-if="form.fields.length" class="form-grid">
          <label v-for="field in form.fields" :key="field.key"><span>{{ field.label }}</span>
            <select v-if="field.type === 'select'" v-model="inputs[field.key]" :required="!field.optional" @change="field.onChange?.(inputs)"><option value="" :disabled="!field.optional">선택하세요</option><option v-for="[value, label] in fieldOptions(field)" :key="value" :value="value">{{ label }}</option></select>
            <textarea v-else-if="field.type === 'textarea'" v-model="inputs[field.key]" rows="3" :required="!field.optional"></textarea>
            <input v-else v-model="inputs[field.key]" :type="field.type" :min="field.type === 'number' ? (field.min ?? 0) : undefined" :max="field.max" :step="field.type === 'number' ? 1 : undefined" :required="!field.optional" />
          </label>
        </div>
        <p v-if="error" role="alert" class="error-message">{{ error }}</p>
        <div class="dialog-actions"><button type="button" class="button" @click="dialog.close()">닫기</button><button type="submit" class="button primary">{{ form.fields.length ? '저장' : '확인' }}</button></div>
      </form>
    </dialog>
  </section>
</template>
