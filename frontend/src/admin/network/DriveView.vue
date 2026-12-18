<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import NetworkMap from './NetworkMap.vue'
import { roadTurn, routeLength, travel } from './drive_motion'
import { along, lanes } from './cartography'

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
const kph = ref(0)
const quiet = computed(() => props.mode==='조용히')
const split = computed(() => props.mode==='분할')
const route = computed(() => [props.trip])
let street, observer, frame, previous, startX, startBearing
let metres = length.value*progress.value
let disposed = false

function draw() {
  const lane = lanes.get(props.trip.vehicle)
  const sample = offset => along(lane, lane.length*Math.max(0,Math.min(1,(metres+offset)/length.value)))
  const curve = roadTurn(sample(-20),sample(34),sample(88))
  street?.draw(metres, bearing.value, high.value, quiet.value, curve, props.trip.label==='매장 배송')
}
function step(now) {
  const dt = previous ? Math.min(.15,(now-previous)/1000) : 0
  previous = now
  const next = travel(metres,length.value,dt*speed.value)
  metres = next.distance
  kph.value = next.kph
  progress.value = metres/length.value
  draw()
  if (metres >= length.value) speed.value = 0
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
watch([bearing,high,quiet],draw)
onMounted(async () => {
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
  disposed = true
  observer?.disconnect()
  cancelAnimationFrame(frame)
  street?.dispose()
})
</script>

<template>
  <div class="journey" :class="{splitView:split,quiet}">
    <div class="street">
      <canvas ref="canvas" aria-label="야간 도심 배송 차량 추적 시뮬레이션"
        @pointerdown="startDrag" @pointermove="rotate" @webglcontextlost.prevent="emit('unavailable')"/>
      <div v-if="loading" class="loading" role="status">주행 화면 준비 중…</div>
      <div class="telemetry">
        <div class="speed"><strong>{{speed?kph:0}}</strong> km/h</div>
        <div class="signal">{{progress>=1?'도착':speed?'모의 주행':'일시 정지'}}</div>
        <div v-if="!quiet" class="destination">
          <svg width="22" height="26" viewBox="0 0 24 28" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M12 26Q3 16 3 11A9 9 0 1 1 21 11Q21 16 12 26Z"/><circle cx="12" cy="11" r="3"/>
          </svg>
          <span><b>{{remaining>=1000?(remaining/1000).toFixed(1)+' km':Math.round(remaining)+' m'}}</b>{{trip.to.name}}</span>
        </div>
      </div>
      <div v-if="progress===1" class="arrival" role="status">{{trip.to.name}} 도착</div>
      <div v-if="!quiet" class="camera-tools">
        <button :aria-pressed="high" @click="high=!high" aria-label="카메라 높이 변경">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
            <path d="M2 8H6L8 5H16L18 8H22V20H2Z"/><circle cx="12" cy="13" r="4"/>
          </svg>{{high?'상공':'후방'}}
        </button>
        <button v-if="bearing" @click="bearing=0">시점 복귀</button>
      </div>
      <div class="drive-dock">
        <div v-if="!quiet" class="trip-heading">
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
          <button :aria-label="'재생 속도 '+(speed||1)+'배'" @click="setSpeed(speed===4?1:(speed||1)*2)">{{speed||1}}×</button>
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
.street::after {content:'';position:absolute;inset:0;pointer-events:none;background:linear-gradient(180deg,#02081cc9,transparent 33%,transparent 68%,#030612ab),radial-gradient(ellipse at center,transparent 53%,#04081a55)}
.loading,.telemetry,.camera-tools,.drive-dock {position:absolute;z-index:1}
.loading {top:50%;width:100%;text-align:center}
.arrival {position:absolute;top:33%;left:50%;transform:translateX(-50%);background:#125fe4;padding:9px 18px;border-radius:16px;font-weight:600;z-index:1}
.arrival::after {content:'';position:absolute;top:100%;left:calc(50% - 9px);border:9px solid transparent;border-top-color:#125fe4}
.telemetry {top:32px;left:3%;pointer-events:none;text-shadow:0 2px 10px #0009}
.speed {font-size:14px;font-weight:600;color:#d1def5}
.speed strong {font:400 clamp(64px,6vw,94px)/1 system-ui;letter-spacing:-.065em;color:white;margin-right:6px}
.signal {display:flex;align-items:center;gap:7px;font-size:15px;font-weight:600;color:#93caff;margin:9px 0}
.signal::before {content:'';width:7px;height:7px;border-radius:50%;background:#60b1ff;box-shadow:0 0 10px #409cff}
.destination {display:flex;gap:9px;align-items:center;position:absolute;left:calc(100% + 37px);top:15px;min-width:180px;color:#d4dff4}
.destination b {display:block;color:white;font-size:20px}
.camera-tools {right:24px;bottom:28px;display:flex;gap:6px}
.journey button,.drive-dock {border:1px solid #ffffff24;background:#091122d9;color:white;backdrop-filter:blur(18px)}
.journey button {display:flex;align-items:center;gap:8px;justify-content:center;padding:10px 14px;border-radius:30px}
.journey button:hover,.journey button[aria-pressed=true] {background:#1c4c8c;color:white}
.drive-dock {bottom:25px;left:50%;transform:translateX(-50%);border-radius:22px;padding:14px 20px;width:min(520px,75%);box-shadow:0 12px 42px #0004}
.trip-heading,.transport {display:flex;align-items:center;gap:14px}
.trip-heading {margin-bottom:10px}
.trip-heading select {border:0;background:none;color:white;font-weight:600;font-size:16px;flex:1;padding:2px 0;cursor:pointer}
.trip-heading option {background:#111b2b}
.trip-heading span {font-size:12px;color:#a1cfff;padding-left:14px;border-left:1px solid #ffffff35}
.transport button {background:#ffffff12;width:36px;height:36px;border:0;padding:0;font-weight:600}
.transport .toggle {background:white;color:#0b1932}
.transport span {font-size:13px;color:#c9d5ee}
.transport input {flex:1;appearance:none;height:5px;padding:0;border:0;background:linear-gradient(to right,#59aaff var(--position),#ffffff38 var(--position));cursor:pointer}
.transport input::-webkit-slider-thumb {appearance:none;width:13px;height:13px;border-radius:50%;background:white}
.quiet .drive-dock {width:265px;padding:6px 12px}
.splitView .camera-tools {right:16px;bottom:153px}
@media(max-width:960px){
  .camera-tools {bottom:150px;right:15px}
  .destination {left:0;top:110px}
  .drive-dock {width:94%;padding:12px 16px}
}
@media(max-width:760px){
  .journey {flex-direction:column}
  .navigator {border:0;border-top:1px solid #ffffff30;flex-basis:34%}
  .navigator .all-map {top:10px}
  .telemetry {top:71px;left:18px}
  .speed strong {font-size:50px}
  .signal {font-size:12px;margin:4px 0}
  .destination {top:3px;left:calc(100% + 18px);font-size:12px;min-width:140px}
  .destination b {font-size:16px}
  .trip-heading select {font-size:13px}
  .trip-heading span {display:none}
  .drive-dock {bottom:12px}
  .camera-tools {bottom:126px}
  .camera-tools button {font-size:12px;padding:7px 10px}
  .splitView .camera-tools {bottom:120px}
}
</style>
