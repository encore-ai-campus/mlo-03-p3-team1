<script setup>
import { computed, ref } from 'vue'
import AppIcon from '../../components/common/AppIcon.vue'
import StatusBadge from '../../components/common/StatusBadge.vue'
import { centerName, dateOffset, isLowStock, logistics, productName } from '../../stores/logistics.js'
import { quantity, sections } from '../logistics/sections.js'

const center = ref('')
const days = ref(7)
const today = dateOffset()
const dateLabel = new Intl.DateTimeFormat('ko-KR', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' }).format(new Date(`${today}T00:00:00`))
const firstDate = computed(() => dateOffset(1 - days.value))
const inCenter = (record) => !center.value || record.center === center.value
const inPeriod = (date) => date >= firstDate.value && date <= today
const orders = computed(() => logistics.orders.filter((item) => inCenter(item) && inPeriod(item.date)))
const inbound = computed(() => logistics.inbound.filter((item) => inCenter(item) && item.status === 'completed' && inPeriod(item.completedAt ?? item.date)))
const outbound = computed(() => logistics.outbound.filter((item) => inCenter(item) && item.status === 'shipped' && inPeriod(item.shippedAt)))
const waiting = computed(() => logistics.outbound.filter((item) => inCenter(item) && ['requested', 'picking', 'picked', 'packed'].includes(item.status)))
const low = computed(() => new Set(logistics.inventory.filter((item) => inCenter(item) && isLowStock(item)).map((item) => `${item.center}/${item.sku}`)).size)

const metrics = computed(() => [
  { label: '접수 주문', total: orders.value.length, text: '선택 기간 기준', icon: 'clipboard', tone: 'green', section: 'orders' },
  { label: '입고 완료', total: inbound.value.length, text: '선택 기간 기준', icon: 'inbound', tone: 'teal', section: 'inbound', status: 'completed' },
  { label: '출고 완료', total: outbound.value.length, text: '선택 기간 기준', icon: 'outbound', tone: 'blue', section: 'outbound', status: 'shipped' },
  { label: '재고 부족', total: low.value, text: '센터별 안전재고 미만', icon: 'warning', tone: 'amber', section: 'inventory' },
])

function metricQuery(metric) {
  const query = center.value ? { center: center.value } : {}
  if (metric.section === 'inventory') return { ...query, filter: 'low' }
  return { ...query, from: firstDate.value, to: today, status: metric.status }
}

const chart = computed(() => Array.from({ length: days.value }, (_, index) => {
  const date = dateOffset(index + 1 - days.value)
  return {
    date, label: `${Number(date.slice(5, 7))}/${Number(date.slice(8))}`,
    inbound: inbound.value.filter((item) => (item.completedAt ?? item.date) === date).length,
    outbound: outbound.value.filter((item) => item.shippedAt === date).length,
  }
}))
const chartStep = computed(() => Math.max(1, Math.ceil(Math.max(1, ...chart.value.flatMap((item) => [item.inbound, item.outbound])) / 4)))
const chartMax = computed(() => chartStep.value * 4)
const ticks = computed(() => Array.from({ length: 5 }, (_, index) => chartMax.value - index * chartStep.value))

const shipping = computed(() => {
  const batches = logistics.delivery.filter((item) => inCenter(item) && inPeriod(item.date))
  const groups = [['delivered', '배송 완료'], ['in_transit', '배송 중'], ['ready', '배송 준비']]
    .map(([status, label]) => ({ status, label, count: batches.filter((item) => item.status === status).length }))
  const rate = batches.length ? Math.round(groups[0].count / batches.length * 100) : 0
  return { groups, rate, total: batches.length }
})

const tasks = computed(() => [
  ...logistics.inbound.filter((item) => inCenter(item) && ['requested', 'inspecting'].includes(item.status))
    .map((item) => ({ ...item, section: 'inbound', title: productName(item.sku), label: item.status === 'requested' ? '입고 검수 대기' : '입고 확정 대기', icon: 'inbound', tone: 'teal' })),
  ...waiting.value.map((item) => ({ ...item, section: 'outbound', title: item.orderId, label: '출고 작업 대기', icon: 'outbound', tone: 'blue' })),
  ...logistics.orders.filter((item) => inCenter(item) && item.status === 'pending' && item.payment === 'paid')
    .map((item) => ({ ...item, section: 'orders', title: item.id, label: '센터 배정 대기', icon: 'clipboard', tone: 'amber' })),
  ...logistics.returns.filter((item) => inCenter(item) && ['return_requested', 'received', 'return_inspecting'].includes(item.status))
    .map((item) => ({ ...item, section: 'returns', title: productName(item.sku), label: item.status === 'return_requested' ? '반품 회수 대기' : '반품 검수 대기', icon: 'return', tone: 'amber' })),
])

const recent = computed(() => logistics.history.filter((event) => {
  if (!Object.hasOwn(sections, event.section)) return false
  const record = logistics[event.section].find((item) => item.id === event.recordId)
  return record && inCenter(record)
}).slice(0, 5))

function eventTime(timestamp) {
  return new Intl.DateTimeFormat('ko-KR', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }).format(new Date(timestamp))
}
</script>

<template>
  <section aria-labelledby="dashboard-title">
    <div class="page-heading">
      <div><p class="date-caption"><AppIcon name="calendar" />{{ dateLabel }}</p><h1 id="dashboard-title">물류 대시보드</h1><p class="page-description">주문부터 배송까지, 물류센터의 운영 현황을 확인하세요.</p></div>
      <div class="page-controls">
        <label><span class="sr-only">조회 기간</span><select v-model.number="days"><option :value="7">최근 7일</option><option :value="1">오늘</option></select></label>
        <label><span class="sr-only">물류센터</span><select v-model="center"><option value="">전체 물류센터</option><option v-for="item in logistics.centers" :key="item.id" :value="item.id">{{ item.name }}</option></select></label>
      </div>
    </div>

    <div class="metric-grid">
      <RouterLink v-for="metric in metrics" :key="metric.label" :to="{ name: metric.section, query: metricQuery(metric) }" class="card metric-card">
        <span class="metric-icon" :data-tone="metric.tone"><AppIcon :name="metric.icon" /></span><AppIcon name="arrow" class="metric-arrow" />
        <span class="metric-label">{{ metric.label }}</span>
        <strong>{{ quantity(metric.total) }}<small>{{ metric.section === 'inventory' ? 'SKU' : '건' }}</small></strong>
        <span class="metric-caption">{{ metric.text }}</span>
      </RouterLink>
    </div>

    <div class="dashboard-grid">
      <article class="card chart-card">
        <div class="card-heading"><div><h2>입출고 추이</h2><p>일별 입고 및 출고 완료 건수</p></div><div class="chart-legend"><span><i></i>입고</span><span><i></i>출고</span></div></div>
        <div class="chart" role="img" :aria-label="chart.map((point) => `${point.label} 입고 ${point.inbound}건, 출고 ${point.outbound}건`).join('. ')">
          <div class="chart-axis" aria-hidden="true"><span v-for="tick in ticks" :key="tick">{{ tick }}</span></div>
          <div class="chart-groups" aria-hidden="true">
            <div class="chart-lines"><span v-for="tick in ticks" :key="tick"></span></div>
            <div v-for="point in chart" :key="point.date" class="chart-point">
              <div class="chart-bars" :title="`${point.label} · 입고 ${point.inbound}건 · 출고 ${point.outbound}건`"><i :style="{ height: `${point.inbound / chartMax * 100}%` }"></i><i :style="{ height: `${point.outbound / chartMax * 100}%` }"></i></div>
              <span>{{ point.label }}</span>
            </div>
          </div>
        </div>
      </article>

      <article class="card shipping-card">
        <div class="card-heading"><div><h2>배송 현황</h2><p>선택 기간에 등록된 배송 기준</p></div><RouterLink :to="{ name: 'delivery' }" class="card-link" aria-label="배송 관리"><AppIcon name="arrow" /></RouterLink></div>
        <div class="delivery-content">
          <div class="delivery-ring" :style="{ '--progress': `${shipping.rate}%` }" role="img" :aria-label="`배송 완료율 ${shipping.rate}%`"><div><strong>{{ shipping.rate }}<small>%</small></strong><span>배송 완료율</span></div></div>
          <ul class="delivery-legend"><li v-for="item in shipping.groups" :key="item.status" :data-status="item.status"><i></i><span>{{ item.label }}</span><strong>{{ quantity(item.count) }}건</strong></li></ul>
        </div>
      </article>

      <article class="card tasks-card">
        <div class="card-heading"><div><h2>처리 대기 작업 <span class="count-label">{{ tasks.length }}</span></h2><p>확인이 필요한 입고, 출고, 주문 및 반품</p></div></div>
        <div class="card-list">
          <RouterLink v-for="item in tasks" :key="item.id" :to="{ name: item.section, query: { record: item.id } }" class="activity-row">
            <span class="activity-icon" :data-tone="item.tone"><AppIcon :name="item.icon" /></span><div><strong>{{ item.label }}</strong><small>{{ item.title }} · {{ centerName(item.center) }}</small></div><AppIcon name="chevron" class="row-end" />
          </RouterLink>
          <p v-if="!tasks.length" class="empty-state">대기 중인 작업이 없습니다.</p>
        </div>
      </article>

      <article class="card recent-card">
        <div class="card-heading"><div><h2>최근 작업</h2><p>물류 업무에서 기록된 변경 이력</p></div><span class="heading-icon"><AppIcon name="clock" /></span></div>
        <div class="card-list">
          <RouterLink v-for="event in recent" :key="event.id" :to="{ name: event.section, query: { record: event.recordId } }" class="activity-row">
            <span class="activity-icon" data-tone="green"><AppIcon name="activity" /></span><div><strong>{{ event.action }}</strong><small>{{ event.recordId }}</small></div><time class="row-end" :datetime="event.timestamp">{{ eventTime(event.timestamp) }}</time>
          </RouterLink>
          <p v-if="!recent.length" class="empty-state">기록된 작업이 없습니다.</p>
        </div>
      </article>
    </div>
  </section>
</template>
