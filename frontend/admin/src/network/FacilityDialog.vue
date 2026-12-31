<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { renewals } from '../shared/admin_api'
import { format, getFacility } from '../shared/simulation'
import { warehouseUrl } from '../shared/virtual_warehouse'
import StockOverview from './StockOverview.vue'
import InventoryMovements from './InventoryMovements.vue'
import IntegratedStock from './IntegratedStock.vue'
import StockOperation from './StockOperation.vue'
import { request } from './warehouse'
import { koreaDate, matchesProduct, movements, summarizeMovements } from './movements'

const props = defineProps(['site','product','ledger','facilities'])
const emit = defineEmits(['close', 'overview', 'stock-changed'])
const dialog = ref()
const tab = computed(() => props.ledger)
const now = Date.now()
const today = koreaDate(now)
const expectedDate = computed(() => {
  if (props.site.expected === 0) return '없음'
  return props.site.days == null ? '미집계' : koreaDate(now,-props.site.days)
})
const search = ref(props.product ? String(props.product.id) : '')
const page = ref(1)
const size = 12
const rows = ref([])
const revision = ref(0)
function stockChanged() {
  revision.value += 1
  emit('stock-changed')
}
const failure = ref('')
const pending = ref(false)
const history = computed(() => movements(props.site.id,rows.value,now))
const todayStats = computed(() => summarizeMovements(history.value.filter(r => r.date === today)))
const isHistory = computed(() => tab.value === 'movements')
const results = computed(() => rows.value.filter(item => matchesProduct(item,search.value)))
const pages = computed(() => Math.ceil(results.value.length/size))
const current = computed(() => results.value.slice((page.value-1)*size,page.value*size))
const metrics = computed(() => [
  ['현재 재고',props.site.stock],['최대 수용량',props.site.capacity],
  ['금일 모의 입고',todayStats.value.inbound],
  ['금일 모의 출고',todayStats.value.outbound],
  ['모의 입고 예정',props.site.expected ?? '미집계'],['모의 출고 대기',props.site.pending ?? '미집계'],
])
function zoomOut(event) {
  if (props.ledger || event.deltaY <= 0 || event.ctrlKey) return
  event.preventDefault()
  emit('overview')
}
onMounted(() => dialog.value.showModal?.())
watch([tab,search], () => { page.value = 1 })
watch([page,tab,search], () => dialog.value?.querySelector('.ledger')?.scrollTo(0,0))
watch(() => [props.site.id,renewals.value,isHistory.value,revision.value], async ([id, , activeHistory], _, cleanup) => {
  const controller = new AbortController()
  cleanup(() => controller.abort())
  rows.value = []
  page.value = 1
  failure.value = ''
  pending.value = !activeHistory
  if (activeHistory) return
  try {
    const data = await request('/'+encodeURIComponent(id)+'/stock', controller.signal)
    if (!controller.signal.aborted) rows.value = data
  } catch (e) {
    if (!controller.signal.aborted) failure.value = e.message
  } finally {
    if (!controller.signal.aborted) pending.value = false
  }
}, { immediate:true })
</script>

<template>
  <component :is="ledger ? 'section' : 'dialog'" ref="dialog" :class="ledger ? 'records' : 'facility-dialog'"
    aria-labelledby="site-title" @close="emit('close')" @click.self="dialog.close?.()" @wheel.self="zoomOut">
    <div class="sheet">
      <RouterLink v-if="ledger" class="back" :to="{name:'network',params:{ledger:''},query:{facility:site.id}}">← 거점 상세로 돌아가기</RouterLink>
      <div class="site-head" @wheel="zoomOut">
        <div>
          <small>{{site.type}} · {{site.id}}</small>
          <h2 id="site-title">{{site.name}} <span :data-status="site.status">{{site.status}}</span></h2>
          <p v-if="site.address">{{site.address}}</p>
        </div>
        <div class="actions">
          <button v-if="!ledger" class="overview" @click="emit('overview')">전국 보기</button>
          <a v-if="!ledger && warehouseUrl(site)" class="overview" :href="warehouseUrl(site)" target="_blank" rel="noopener"
            title="새 탭에서 열립니다. 입고·출고를 등록하면 실제 재고가 바뀝니다.">물류센터 운영관리</a>
          <RouterLink v-if="getFacility(site.id)" :to="{name:'analytics',query:{facility:site.id}}">거점 분석 ↗</RouterLink>
          <button v-if="!ledger" class="close" aria-label="거점 상세 닫기" autofocus @click="dialog.close()">×</button>
        </div>
      </div>
      <dl v-if="!ledger" class="metrics">
        <div v-for="[label,value] in metrics" :key="label">
          <dt>{{label}}</dt><dd>{{(pending || failure) && label.startsWith('금일') ? '—' : format(value)}}</dd>
        </div>
      </dl>
      <div v-if="!ledger" class="utilization">
        적재율 <b>{{site.utilization == null ? '—' : site.utilization.toFixed(1)+'%'}}</b>
        <progress v-if="site.utilization != null" :value="site.utilization" max="100" aria-label="적재율"/>
        <b v-if="site.delayed" class="out">배송 지연 {{format(site.delayed)}}건</b>
        <span>모의 입고 예정일 <b>{{expectedDate}}</b></span>
      </div>
      <div class="sections">
        <strong v-if="!ledger">재고 및 발주 판단</strong>
        <RouterLink v-for="[id,label] in [['movements','입출고 내역'],['stock','상품별 재고']]" :key="id"
          :to="{name:'network',params:{ledger:id},query:{facility:site.id}}" :aria-current="ledger===id ? 'page' : null">
          {{label}}{{ledger ? '' : ' ↗'}}
        </RouterLink>
        <small v-if="!isHistory">단위 개</small>
      </div>
      <StockOperation v-if="ledger === 'stock' && facilities?.length" :site="site" :facilities="facilities"
        :initial-product="product" @changed="stockChanged"/>
      <IntegratedStock v-if="!ledger && ['오프라인 매장','중앙 물류센터','지역 물류센터'].includes(site.type)" :site="site"/>
      <InventoryMovements v-if="isHistory" :warehouse-id="site.id" :product-id="product?.id"/>
      <p v-else-if="pending" role="status">상품 재고를 불러오는 중입니다.</p>
      <p v-else-if="failure" role="alert">{{failure}}</p>
      <StockOverview v-else-if="!ledger" :site="site" :items="rows" :history="history" :now="now" :product="product"/>
      <template v-else>
        <div class="criteria">
          <input type="search" v-model="search" placeholder="상품명 · 브랜드 · 상품 ID" aria-label="거점 상품 검색">
        </div>
        <div class="totals"><b>{{format(results.length)}}종</b></div>
        <p v-if="!results.length" role="status">조건에 맞는 내역이 없습니다.</p>
        <div v-else class="ledger">
            <table aria-label="상품별 재고">
              <thead><tr><th>상품 ID</th><th class="name">상품명</th><th>거점 재고</th><th>전체 재고</th></tr></thead>
              <tbody><tr v-for="item in current" :key="item.id">
                <td>{{item.id}}</td><td class="name">{{item.name}}</td><td><b>{{format(item.quantity)}}</b></td><td>{{format(item.total)}}</td>
              </tr></tbody>
            </table>
          </div>
          <div class="pager" v-if="pages>1">
            <button :disabled="page===1" @click="page--">이전</button>{{page}} / {{pages}}
            <button :disabled="page===pages" @click="page++">다음</button>
          </div>
      </template>
      <section v-if="!ledger && site.type === '오프라인 매장'" class="store-preview" aria-labelledby="store-preview-title">
        <div class="store-preview-head">
          <h3 id="store-preview-title">{{site.name}} 3D 매장</h3>
          <span>시뮬레이션</span>
        </div>
        <iframe src="/assets/offline_store.html" :title="`${site.name} 3D 매장 시뮬레이션`" loading="lazy" allowfullscreen></iframe>
      </section>
    </div>
  </component>
</template>

<style scoped>
.facility-dialog {width:min(1420px,97vw);max-width:none;height:min(1080px,96dvh);max-height:none;border:none;padding:0;border-radius:24px;color:#193223;box-shadow:0 20px 90px #19312344;overscroll-behavior:contain}
.facility-dialog::backdrop {background:#13352766;backdrop-filter:blur(4px)}
.facility-dialog[open] {animation:facility-enter 180ms ease-out}
.facility-dialog[open]::backdrop {animation:facility-backdrop 180ms ease-out}
@keyframes facility-enter {from {opacity:0;transform:translateY(8px) scale(.985)}}
@keyframes facility-backdrop {from {opacity:0}}
@media(prefers-reduced-motion:reduce) {
  .facility-dialog[open],.facility-dialog[open]::backdrop {animation:none}
}
.sheet {padding:26px 32px;min-height:100%;overflow-wrap:anywhere}
.site-head,.actions,.sections,.criteria,.totals,.pager,.utilization {display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.site-head {justify-content:space-between;align-items:flex-start}
.site-head h2 {font-size:26px;margin:6px 0}
.site-head h2 span {display:inline-block;vertical-align:middle;background:#f2f6ee;padding:5px 10px;font-size:13px;border-radius:24px}
.site-head a {color:#246c18;text-decoration:none;font-weight:700}
.site-head .overview {color:#246c18;background:#edf3ea;border:0;border-radius:8px;padding:8px 12px;font-weight:700}
.sheet .close {border:0;background:#edf3ea;font-size:23px;width:38px;height:38px;padding:0;border-radius:50%}
.sheet p {margin:8px 0;color:#516552}
.metrics {display:grid;grid-template-columns:repeat(6,1fr);background:#f3f8f0;border-radius:15px;margin:16px 0 10px;padding:18px 0}
.metrics div {padding-inline:18px}
.metrics div+div {border-left:1px solid #dfe8dc}
.metrics dd {font-size:clamp(17px,1.6vw,22px);margin:5px 0 0;font-weight:750}
.utilization {font-size:13px}
.utilization progress {accent-color:#3bb408;max-width:30%}
.utilization span {margin-left:auto}
.sections {border-bottom:1px solid #d8e2d5;margin:18px 0}
.sections strong {font-size:20px;margin-right:12px}
.back {display:inline-block;margin-bottom:18px}
.records {min-width:0;background:white;border-radius:20px}
.records .ledger {max-height:56dvh}
.back,.sections a {color:#236615;text-decoration:none}
.sections a {font-weight:700;border:0;background:none;border-radius:0;padding:13px 10px;border-bottom:3px solid transparent;font-size:16px}
.sections a:hover,.sections a.router-link-exact-active {color:#185d0c;border-color:var(--lime)}
.sections small {margin-left:auto}
.criteria input[type=search] {flex:1;min-width:180px}
.criteria button[aria-pressed=true] {background:var(--lime);color:#113105;border-color:var(--lime);font-weight:700}
.totals {gap:20px;margin:15px 0 8px}
.totals strong,.ledger b {color:#227410}
.sheet .out,.sheet [role=alert] {color:#b2263d}
.ledger {overflow:auto;max-height:clamp(250px,36dvh,430px)}
.ledger thead th {position:sticky;top:0}
.ledger tr:nth-child(even) {background:#fbfcfa}
.ledger .name {min-width:220px;text-align:left;white-space:normal;overflow-wrap:anywhere}
.ledger th,.ledger td {padding:12px 10px}
.ledger th {background:#f5f8f3}
.ledger tbody tr:hover {background:#f7fcf4}
.pager {justify-content:center;margin-top:16px}
.store-preview {margin-top:24px}
.store-preview-head {display:flex;align-items:baseline;flex-wrap:wrap;gap:8px 12px;margin-bottom:10px}
.store-preview-head h3 {margin:0;font-size:18px}
.store-preview-head span {color:#526553;font-size:13px}
.store-preview iframe {display:block;width:100%;height:clamp(380px,62dvh,640px);border:1px solid #d8e2d5;border-radius:14px;background:#edf1eb}
.sheet button:disabled {opacity:.5;cursor:default}
@media(max-width:850px){
  .sheet {padding:18px}
  .metrics {grid-template-columns:repeat(3,1fr);row-gap:16px}
  .metrics div {padding-inline:8px}
  .metrics dd {font-size:17px}
  .site-head h2 {font-size:20px}
  .sheet .close {position:absolute;top:15px;right:15px}
  .sheet .actions:has(.close) {margin-right:48px}
  .site-head>div:first-child {padding-right:36px}
  .sections {gap:4px}
  .sections strong {width:100%}
  .sections a {font-size:14px;padding:10px 4px}
  .sections small {font-size:11px}
  .criteria {gap:5px}
  .criteria input[type=date] {width:46%;padding:7px 3px}
  .totals {gap:9px;font-size:12px}
}
</style>
