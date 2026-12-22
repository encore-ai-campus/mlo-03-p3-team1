<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import NetworkMap from './NetworkMap.vue'
import { arrivalPlan, roadTurn, routeLength, travel } from './drive_motion'
import { along, laneFor } from './cartography'

const props = defineProps(['mode','trip','fleet'])
const emit = defineEmits(['vehicle','unavailable','map'])
const speed = defineModel('speed')
const canvas = ref()
const loading = ref(true)
const high = ref(false)
const bearing = ref(0)
const length = computed(() => routeLength(props.trip.path))
const progress = defineModel('progress')
const remaining = computed(() => (1-progress.value)*length.value)
const now = ref(Date.now())
const scheduled = ref(0)
function plan(distanceLeft) {
  now.value = Date.now()
  // 차량별 실제 배차표가 없어 도착 거점의 모의 지연 상태를 반영한다.
  const late = props.trip.to.status === '배송 지연' ? 15 : 0
  scheduled.value = arrivalPlan(distanceLeft, now.value, 0).eta - late*60000
}
plan(remaining.value)
const arrival = computed(() => arrivalPlan(remaining.value,now.value,scheduled.value))
const clock = new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',hourCycle:'h23',hour:'2-digit',minute:'2-digit'})
const etaText = computed(() => {
  const day = ms => Math.floor((ms + 9*3600000) / 86400000)
  return (day(arrival.value.eta)>day(now.value) ? '내일 ' : '') + clock.format(arrival.value.eta)
})
let timer
const split = computed(() => props.mode==='분할')
const route = computed(() => [props.trip])
let street, observer, frame, previous, startX, startBearing
let metres = length.value*progress.value
let disposed = false

function draw() {
  const lane = laneFor(props.trip)
  const sample = offset => along(lane, lane.length*Math.max(0,Math.min(1,(metres+offset)/length.value)))
  const curve = roadTurn(sample(-20),sample(34),sample(88))
  street?.draw(metres, bearing.value, high.value, curve, props.trip.label==='매장 배송')
}
function step(frameTime) {
  const dt = previous ? Math.min(.15,(frameTime-previous)/1000) : 0
  previous = frameTime
  const next = travel(metres,length.value,speed.value ? dt : 0)
  metres = next.distance
  progress.value = metres/length.value
  draw()
  if (metres >= length.value) { now.value = Date.now(); speed.value = 0 }
  else if (speed.value) frame = requestAnimationFrame(step)
}
function play() {
  if (!street) return
  cancelAnimationFrame(frame)
  previous = 0
  step(performance.now())
}
function seek(value) {
  metres = Number(value)*length.value
  progress.value = Number(value)
  plan(length.value - metres)
  play()
}
function setSpeed(value) {
  if (progress.value>=1) seek(0)
  speed.value=value
}
function rotate(e) {
  if (!canvas.value.hasPointerCapture(e.pointerId)) return
  bearing.value = Math.max(-1.2, Math.min(1.2,startBearing+(startX-e.clientX)/240))
}
function startDrag(e) {
  canvas.value.setPointerCapture(e.pointerId)
  startX = e.clientX
  startBearing = bearing.value
}
watch(() => props.trip, () => seek(progress.value))
watch(speed,play)
watch([bearing,high],draw)
onMounted(async () => {
  timer = setInterval(() => { if (progress.value < 1) now.value = Date.now() }, 1000)
  try {
    const {createStreet} = await import('./drive_scene')
    if (disposed) return
    street = createStreet(canvas.value)
    function resize() {
      street.resize(canvas.value.clientWidth,canvas.value.clientHeight)
      draw()
    }
    observer = new ResizeObserver(resize)
    observer.observe(canvas.value)
    resize()
    play()
    loading.value = false
  } catch (error) {
    console.error(error)
    if (!disposed) emit('unavailable')
  }
})
onUnmounted(() => {
  clearInterval(timer)
  disposed = true
  observer?.disconnect()
  cancelAnimationFrame(frame)
  street?.dispose()
})
</script>

<template>
  <div class="journey" :class="{splitView:split}">
    <div class="street">
      <canvas ref="canvas" aria-label="주간 도심 배송 차량 추적 시뮬레이션"
        @pointerdown="startDrag" @pointermove="rotate" @webglcontextlost.prevent="emit('unavailable')"/>
      <div v-if="loading" class="loading" role="status">주행 화면 준비 중…</div>
      <div class="telemetry">
        <div class="route-title"><i></i>{{trip.to.name}} <small>{{progress>=1?'도착':speed?'모의 주행':'일시 정지'}}</small></div>
        <dl>
          <div><dt>남은 거리</dt><dd>{{remaining>=1000?(remaining/1000).toFixed(1)+' km':Math.ceil(remaining)+' m'}}</dd></div>
          <div><dt>{{progress>=1?'도착 시각':'도착 예정'}}</dt><dd>{{etaText}}</dd></div>
          <div><dt>운송 상태</dt><dd :class="{late:arrival.delay}">{{arrival.delay ? arrival.delay+'분 지연' : progress>=1?'도착 완료':'정상 운송'}}</dd></div>
        </dl>
      </div>
      <div v-if="progress===1" class="arrival" role="status">{{trip.to.name}} 도착</div>
      <div class="camera-tools">
        <button :aria-pressed="high" @click="high=!high" aria-label="카메라 높이 변경">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
            <path d="M2 8H6L8 5H16L18 8H22V20H2Z"/><circle cx="12" cy="13" r="4"/>
          </svg>{{high?'상공':'후방'}}
        </button>
        <button v-if="bearing" @click="bearing=0">시점 복귀</button>
      </div>
      <div class="drive-dock">
        <div class="trip-heading">
          <select aria-label="추적 차량" :value="trip.vehicle" @change="emit('vehicle',$event.target.value)">
            <option v-for="item in fleet" :key="item.vehicle" :value="item.vehicle">
              {{item.vehicle}} · {{item.from.name}} → {{item.to.name}}
            </option>
          </select>
          <span>{{trip.label}}</span>
        </div>
        <div class="transport">
          <button class="toggle" :aria-label="speed?'일시 정지':'재생'" @click="setSpeed(speed?0:1)">
            <svg width="17" height="17" viewBox="0 0 20 20" fill="currentColor">
              <path :d="speed?'M4 3H8V17H4ZM12 3H16V17H12Z':'M4 2L18 10L4 18Z'"/>
            </svg>
          </button>
          <input type="range" aria-label="노선 진행률" min="0" max="1" step=".0001" :value="progress"
            :style="{'--position':progress*100+'%'}" @input="seek($event.target.value)">
          <span>{{Math.floor(progress*100)}}%</span>
        </div>
      </div>
    </div>
    <div v-if="split" class="navigator">
      <NetworkMap :trips="route" :focus="trip" :selected="trip.from" :places="[]" :speed="0"
        :progress="progress" @select="emit('map')" @region="emit('map')"/>
      <button class="all-map" @click="emit('map')">전체 지도 ↗</button>
      <div class="credits">
        <a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>
        · <a href="https://github.com/tilezen/joerd/blob/master/docs/attribution.md">Mapzen Terrain</a>
      </div>
    </div>
  </div>
</template>

<style scoped>
.journey {height:100%;display:flex}
.street,.navigator {position:relative;overflow:hidden;min-width:0;flex:1}
.navigator {flex:0 0 35%;border-left:1px solid #ffffff30}
.navigator .atlas {height:100%}
.navigator .all-map {position:absolute;top:95px;left:18px}
.navigator .credits {top:auto;bottom:6px}
.street canvas {width:100%;height:100%;display:block;cursor:grab;touch-action:none}
.street canvas:active {cursor:grabbing}
.loading,.telemetry,.camera-tools,.drive-dock {position:absolute;z-index:1}
.loading {top:50%;width:100%;text-align:center}
.arrival {position:absolute;top:33%;left:50%;transform:translateX(-50%);background:#266923;padding:9px 18px;border-radius:16px;font-weight:600;z-index:1}
.arrival::after {content:'';position:absolute;top:100%;left:calc(50% - 9px);border:9px solid transparent;border-top-color:#266923}
.telemetry {top:24px;left:24px;pointer-events:none;background:#fffffff5;color:#173124;box-shadow:0 6px 32px #20362726;border-radius:20px;padding:18px 22px;max-width:calc(100% - 48px)}
.route-title {display:flex;gap:9px;align-items:center;font-size:18px;font-weight:750}
.route-title i {width:12px;height:12px;border:3px solid #267c11;border-radius:50%;background:var(--lime)}
.route-title small {margin-left:auto;font-size:12px;color:#496250}
.telemetry dl {display:flex;margin:16px 0 0;gap:18px}
.telemetry dl div+div {border-left:1px solid #dce7db;padding-left:18px}
.telemetry dd {font-size:21px;margin:4px 0 0;font-weight:750;white-space:nowrap}
.telemetry dl div:last-child dd {color:#287410}
.telemetry dl div:last-child dd.late {color:#b62739}
.camera-tools {right:24px;bottom:28px;display:flex;gap:6px}
.journey button,.drive-dock {border:1px solid #ffffff24;background:#fffffff5;color:#193822;backdrop-filter:blur(18px)}
.journey button {display:flex;align-items:center;gap:8px;justify-content:center;padding:10px 14px;border-radius:30px}
.journey button:hover,.journey button[aria-pressed=true] {background:#286920;color:white}
.drive-dock {bottom:25px;left:50%;transform:translateX(-50%);border-radius:22px;padding:14px 20px;width:min(520px,75%);box-shadow:0 12px 42px #0004}
.trip-heading,.transport {display:flex;align-items:center;gap:14px}
.trip-heading {margin-bottom:10px}
.trip-heading select {min-width:0;text-overflow:ellipsis;border:0;background:none;color:#193822;font-weight:600;font-size:16px;flex:1;padding:2px 0;cursor:pointer}
.trip-heading option {background:white}
.trip-heading span {font-size:12px;color:#436448;padding-left:14px;border-left:1px solid #dae4d7}
.transport button {background:#ffffff12;width:36px;height:36px;border:0;padding:0;font-weight:600}
.transport .toggle {background:var(--lime);color:#153412}
.transport span {font-size:13px;color:#385840}
.transport input {flex:1;appearance:none;height:5px;padding:0;border:0;background:linear-gradient(to right,var(--lime) var(--position),#dbe6d8 var(--position));cursor:pointer}
.transport input::-webkit-slider-thumb {appearance:none;width:13px;height:13px;border-radius:50%;background:#257a18}
.splitView .camera-tools {right:16px;bottom:153px}
@media(max-width:960px){
  .camera-tools {bottom:150px;right:15px}
  .drive-dock {width:94%;padding:12px 16px}
}
@media(max-width:760px){
  .journey {flex-direction:column}
  .navigator {border:0;border-top:1px solid #ffffff30;flex-basis:34%}
  .navigator .all-map {top:10px}
  .telemetry {top:68px;left:12px;padding:12px;max-width:calc(100% - 24px);width:calc(100% - 24px)}
  .route-title {font-size:14px}
  .telemetry dl {gap:6px;margin-top:10px;justify-content:space-between}
  .telemetry dl div+div {padding-left:7px}
  .telemetry dd {font-size:15px}
  .telemetry dt {font-size:11px}
  .trip-heading select {font-size:13px}
  .trip-heading span {display:none}
  .drive-dock {bottom:12px}
  .camera-tools {bottom:126px}
  .camera-tools button {font-size:12px;padding:7px 10px}
  .splitView .camera-tools {bottom:120px}
}
</style>
