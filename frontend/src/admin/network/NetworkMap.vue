<script setup>
import { computed, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { Deck, WebMercatorViewport } from '@deck.gl/core'
import { GeoJsonLayer, LineLayer, ScatterplotLayer } from '@deck.gl/layers'
import korea from './korea.json'
import { central, positions, regionForFeature, regions } from './routes'

const props = defineProps(['region', 'places', 'trips', 'selected'])
const emit = defineEmits(['region', 'select'])
const root = ref(null)
const canvas = ref(null)
const fallback = ref(false)
const camera = shallowRef(null)
const hover = shallowRef(null)
const viewport = computed(() => camera.value && new WebMercatorViewport(camera.value))
let deck, observer, animation
let minZoom = 5

function fit(animate = true) {
  const { clientWidth: width, clientHeight: height } = root.value
  if (!width || !height) return
  const base = new WebMercatorViewport({ width, height })
  const national = base.fitBounds([[124.5,33.12],[131.1,38.72]], { padding: 32 })
  minZoom = national.zoom
  let target = national
  if (props.region) {
    const points = props.region.ids.map(id => positions[id])
    const xs = points.map(p => p[0])
    const ys = points.map(p => p[1])
    target = base.fitBounds([[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]],
      { padding: Math.min(105, width * 0.26), maxZoom: 10 })
  }
  const { longitude, latitude, zoom } = target
  move({ width, height, longitude, latitude, zoom, minZoom, maxZoom: 12 }, animate)
}

function move(target, animate = true) {
  cancelAnimationFrame(animation)
  const start = camera.value
  if (!start || !animate || matchMedia('(prefers-reduced-motion: reduce)').matches) {
    camera.value = target
    return
  }
  const time = performance.now()
  function frame(now) {
    const t = Math.min(1, Math.max(0, (now - time) / 620))
    const progress = t * t * (3 - 2 * t)
    const next = { ...target }
    for (const key of ['longitude','latitude','zoom']) {
      next[key] = start[key] + (target[key] - start[key]) * progress
    }
    camera.value = next
    if (t < 1) animation = requestAnimationFrame(frame)
  }
  animation = requestAnimationFrame(frame)
}

function zoomBy(amount) {
  const current = camera.value
  move({ ...current, zoom: Math.max(minZoom, Math.min(12, current.zoom + amount)) })
}

function color(feature) {
  const region = regionForFeature(feature)
  if (hover.value === region) return [145, 193, 254]
  if (props.region) return props.region === region ? [197, 221, 255] : [232, 238, 245]
  return [[167,203,251],[193,220,246],[178,214,241],[197,225,243],[175,205,247],[163,211,239]][regions.indexOf(region)]
}

function updateLayers() {
  if (!deck || fallback.value) return
  deck.setProps({ layers: [
    new GeoJsonLayer({
      id: 'provinces', data: korea, pickable: true,
      getFillColor: color, getLineColor: [255,255,255], lineWidthMinPixels: 1.4,
      updateTriggers: { getFillColor: [props.region, hover.value] },
      onHover: ({object}) => { hover.value = object ? regionForFeature(object) : null },
      onClick: ({object}) => { if (object) emit('region', regionForFeature(object)) },
    }),
    new LineLayer({
      id: 'routes', data: props.trips, getWidth: 3, getColor: [46,107,224],
      getSourcePosition: d => positions[d.from.id], getTargetPosition: d => positions[d.to.id],
    }),
    new ScatterplotLayer({
      id: 'locations', data: props.places, getPosition: d => positions[d.id],
      radiusUnits: 'pixels', getRadius: d => d === props.selected ? 24 : 15,
      getFillColor: [36,91,223,50], updateTriggers: { getRadius: props.selected },
    }),
  ] })
}

function locate(point) {
  const [x,y] = viewport.value.project(point)
  return { left: x + 'px', top: y + 'px' }
}

// WebGL2가 없는 환경에서도 같은 경계와 투영 좌표를 사용한다.
function outline(feature) {
  const { type, coordinates } = feature.geometry
  const rings = type === 'Polygon' ? coordinates : coordinates.flat()
  return rings.map(ring => 'M' + ring.map(p => viewport.value.project(p).join(',')).join('L') + 'Z').join('')
}

onMounted(() => {
  fit(false)
  observer = new ResizeObserver(() => fit(false))
  observer.observe(root.value)
  if (!canvas.value.getContext('webgl2')) {
    fallback.value = true
    return
  }
  deck = new Deck({
    canvas: canvas.value, viewState: camera.value, controller: { dragRotate: false, touchRotate: false },
    getCursor: ({isDragging, isHovering}) => isDragging ? 'grabbing' : isHovering ? 'pointer' : 'grab',
    onViewStateChange: ({viewState: { longitude, latitude, zoom }}) => {
      cancelAnimationFrame(animation)
      // 초기 캔버스 크기 대신 컨테이너 실측 크기로 HTML 마커를 투영한다.
      camera.value = { ...camera.value, longitude, latitude, zoom }
    },
    onError: error => {
      console.error(error)
      fallback.value = true
    },
  })
  updateLayers()
})
watch(camera, viewState => deck?.setProps({viewState}))
watch([() => props.region, () => props.places, () => props.trips, () => props.selected, hover], updateLayers)
watch(() => props.region, () => {
  hover.value = null
  fit()
})
onUnmounted(() => {
  cancelAnimationFrame(animation)
  observer?.disconnect()
  deck?.finalize()
})
</script>

<template>
  <div ref="root" class="map" aria-label="전국 물류 권역 지도">
    <canvas ref="canvas" v-show="!fallback" />
    <template v-if="camera">
      <svg v-if="fallback" width="100%" height="100%">
        <path v-for="f in korea.features" :key="f.properties.shapeISO" :d="outline(f)"
          :fill="'rgb('+color(f)+')'" stroke="white" stroke-width="1.4"
          @click="emit('region',regionForFeature(f))" @mouseenter="hover=regionForFeature(f)" @mouseleave="hover=null"/>
        <line v-for="trip in trips" :key="trip.vehicle" stroke="#306dea" stroke-width="3"
          :x1="locate(positions[trip.from.id]).left" :y1="locate(positions[trip.from.id]).top"
          :x2="locate(positions[trip.to.id]).left" :y2="locate(positions[trip.to.id]).top"/>
      </svg>
      <template v-if="!region">
        <button v-for="r in regions" :key="r.name" class="area" :style="locate(r.center)"
          @mouseenter="hover=r" @mouseleave="hover=null" @click="emit('region',r)">{{ r.name }}</button>
      </template>
      <span v-for="trip in trips" :key="trip.vehicle" class="truck" :title="trip.vehicle"
        :style="{ ...locate(positions[trip.from.id]), '--x':locate(positions[trip.to.id]).left, '--y':locate(positions[trip.to.id]).top }">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2">
          <path d="M2 17V5H15V17H8M15 9H19L22 13V17H21M15 17H16"/><circle cx="6" cy="17" r="2.5"/><circle cx="18" cy="17" r="2.5"/>
        </svg>
      </span>
      <button v-for="p in places" :key="p.id" class="pin" :style="locate(positions[p.id])"
        :class="{ active: p === selected, main: p === central, national: !region }" :data-state="p.status"
        @click="region ? emit('select', p) : emit('region', regions[0])">
        <svg width="18" height="18" viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.8">
          <path v-if="p.type==='오프라인 매장'" d="M3 10L5 4H19L21 10ZM5 10V20H19V10M10 20V14H14V20"/>
          <path v-else d="M2 21V8L12 3L22 8V21ZM7 21V11H17V21M7 14H17M7 17H17"/>
        </svg>
        <span>{{ p.name }}</span>
      </button>
      <div class="tools">
        <button aria-label="확대" @click="zoomBy(1)">+</button>
        <button aria-label="축소" @click="zoomBy(-1)">−</button>
        <button aria-label="지도 위치 초기화" @click="fit()">◎</button>
      </div>
      <small>Natural Earth · geoBoundaries {{ fallback ? '· 2D' : '· deck.gl' }}</small>
    </template>
  </div>
</template>

<style scoped>
.map { position:relative; overflow:hidden; background:radial-gradient(#d1e1f0 1px,transparent 1px) 0 0/18px 18px,#eef6fc }
canvas, .map > svg { position:absolute; inset:0 }
path { cursor:pointer }
.map .area, .map .pin, .truck { position:absolute; transform:translate(-50%,-50%) }
.map .area { background:none; border:none; color:#264d76; padding:5px; font-size:14px; font-weight:700; text-shadow:0 1px white }
.map .area:hover { color:#123aaf; text-decoration:underline }
.map .pin { display:grid; place-items:center; padding:0; width:32px; height:32px; border:2px solid white; border-radius:50%; color:white; background:#078578; box-shadow:0 3px 9px #14325338 }
.pin[data-state="위험"] { background:#d43c5a }
.pin[data-state="주의"] { background:#c76b08 }
.map .main { background:#235cda }
.pin.active { outline:5px solid #255af02a; z-index:1 }
.pin span { position:absolute; top:34px; white-space:nowrap; color:#183755; font-size:13px; font-weight:700; background:white; border-radius:6px; padding:4px 8px; box-shadow:0 2px 8px #14325320 }
.active span { background:#193764; color:white }
.map .national span { top:0; left:38px }
.tools { position:absolute; bottom:24px; right:20px; display:grid; gap:4px; z-index:2 }
.tools button { padding:2px 10px; font-size:20px }
small { position:absolute; bottom:8px; left:12px; font-size:11px }
.truck { display:grid; place-items:center; background:#173866; padding:4px; border-radius:6px; animation:drive 12s linear infinite; animation-delay:-6s }
@keyframes drive { to { left:var(--x); top:var(--y) } }
@media(prefers-reduced-motion:reduce){ .truck { animation-play-state:paused } }
@media(max-width:600px){
  .map .area { font-size:12px }
  .map .national span { font-size:11px; left:32px }
}
</style>
