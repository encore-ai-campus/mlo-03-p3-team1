<script setup>
import { computed, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { along, laneFor, loadHighways, national, provinces, siteFor, truckSprite } from './cartography'
import { detailTiles } from './detail_tiles'
import { createNationalMap } from './national_map'
import { direction } from './routes'
import { areaOf, palette, regionalStock } from './warehouse'
import terrainUrl from './terrain.webp'

const props = defineProps(['region', 'places', 'trips', 'selected', 'speed', 'focus', 'progress', 'filtered','quantities'])
const emit = defineEmits(['select', 'region', 'track', 'overview'])
const root = ref()
const base = ref()
const traffic = ref()
const nationalHost = ref()
const nationalOverview = computed(() => !props.region && !props.focus && props.progress == null)
const mode = ref('3d')
const nationalError = ref(false)
const show3d = computed(() => !props.focus && props.progress == null && !nationalError.value &&
  (Boolean(props.region) || mode.value === '3d'))
const cameraRevision = ref(0)
let nationalMap
let wheelLockedUntil = 0
const view = shallowRef({ x:0, y:0, k:1 })
const small = ref(false)
const error = ref('')
const controller = new AbortController()
const tiles = detailTiles(draw)
const inspected = ref(null)
const highlighted = computed(() => inspected.value ?? props.focus)
const inbound = '#50df00'
const outbound = '#ff7878'
let highways
const terrain = new Image()
const land = new Path2D()
for (const province of provinces) land.addPath(province.path)
const sprites = [truckSprite(false), truckSprite(true)]
const reduced = matchMedia('(prefers-reduced-motion: reduce)')
let width, height, ratio, minScale, observer, frame, transition, hover
let panelEdge = 0
let elapsed = 0
let lastTime = 0

const labels = computed(() => {
  if (props.focus) return [props.focus.from, props.focus.to]
  if (show3d.value && props.region) return props.places
  if (props.region && props.filtered && props.places.length === 1) return props.places
  if (props.region) return props.places.filter(p => p.id === props.selected?.id || p.id === props.region?.hub)
  return props.places.filter(p => p.id === areaOf(p)?.hub)
})
const summaries = computed(() => props.focus || props.region || props.filtered
  ? new Map() : regionalStock(props.places))
function ring(p) {
  const summary = summaries.value.get(p.id)
  if (!summary) {
    if (!Number.isFinite(p.utilization)) return 'var(--state)'
    return `conic-gradient(var(--state) ${Math.min(100, Math.max(0,p.utilization))}%, #e1e9de 0)`
  }
  let end = 0
  const stops = []
  for (const [status,count] of Object.entries(summary.counts)) {
    if (!count) continue
    end += count
    stops.push(`${palette[status]} 0 ${100*end/summary.total}%`)
  }
  return `conic-gradient(${stops.join(',')})`
}
function describe(p) {
  const summary = summaries.value.get(p.id)
  if (summary) return [areaOf(p).name, p.name, ...Object.entries(summary.counts)
    .map(([status,count]) => status+' '+count+'곳')].join(' · ')
  return p.name+' · '+p.status+(Number.isFinite(p.utilization) ? ' · 적재율 '+Math.round(p.utilization)+'%' : '')
}
function locate(p) {
  if (show3d.value && nationalMap) {
    cameraRevision.value
    return nationalMap.locate(p)
  }
  const [x, y] = siteFor(p)
  const v = view.value
  return { left: v.x + x*v.k + 'px', top: v.y + y*v.k + 'px' }
}
function move(target, animate = true) {
  cancelAnimationFrame(transition)
  const start = view.value
  const begin = performance.now()
  function tick(now) {
    const t = animate && !reduced.matches ? Math.min(1, Math.max(0, (now-begin)/460)) : 1
    const v = {}
    for (const key of ['x','y','k']) v[key] = target[key] + (start[key]-target[key]) * (1-t)**3
    view.value = v
    if (props.progress == null && props.focus && !props.region) tiles.update(v,width,height,ratio)
    draw()
    if (t < 1) transition = requestAnimationFrame(tick)
  }
  tick(begin)
}

function center() {
  return [small.value ? width/2 : (width + panelEdge - 68)/2, height/2 - (small.value ? 8 : 0)]
}
function fit(animate = true) {
  if (show3d.value) {
    nationalMap?.fit(props.region, animate && !reduced.matches)
    return
  }
  const [cx,cy] = center()
  const usable = width - (small.value ? 60 : panelEdge + 126)
  minScale = Math.min(usable / Math.abs(national[1][0]-national[0][0]),
    (height-55) / Math.abs(national[1][1]-national[0][1]))
  const points = props.focus ? laneFor(props.focus).points
    : props.region && props.places.length ? props.places.map(siteFor) : national
  const xs = points.map(p => p[0])
  const ys = points.map(p => p[1])
  const dx = Math.max(...xs) - Math.min(...xs)
  const dy = Math.max(...ys) - Math.min(...ys)
  if (small.value) minScale = Math.min(minScale, Math.max(.12,(width/2-110)/450))
  const k = props.focus ? Math.min(26, (usable-20)/(dx+8), (height-100)/(dy+8))
    : props.region ? Math.max(minScale, Math.min(usable/(dx+75),(height-96)/(dy+72))) : minScale
  move({ x:cx-(Math.min(...xs)+dx/2)*k, y:cy-(Math.min(...ys)+dy/2)*k, k }, animate)
}
function zoom(factor, point = center(), animate = true) {
  if (show3d.value) {
    nationalMap?.zoom(factor, point)
    return
  }
  const { x, y, k } = view.value
  const next = Math.min(32, Math.max(minScale, k*factor))
  const [a,b] = point
  move({ x:a-(a-x)*next/k, y:b-(b-y)*next/k, k:next }, animate)
}
function wheel(event) {
  if (!event.target.closest('canvas, .pin') || event.deltaY === 0) return
  event.preventDefault()
  event.stopPropagation()
  if (performance.now() < wheelLockedUntil) return
  const point = local(event)
  const delta = event.deltaY * (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? height : 1)
  const factor = Math.exp(-Math.max(-160, Math.min(160, delta)) * .0025)
  const target = nationalOverview.value && factor > 1 && wheelRegion(event, point)
  let magnification
  if (show3d.value) magnification = nationalMap?.zoom(factor, point)
  else {
    zoom(factor, point, false)
    magnification = view.value.k / minScale
  }
  if (target && magnification >= 1.6) {
    wheelLockedUntil = performance.now() + 480
    emit('region', target)
  } else if (props.region && !props.focus && props.progress == null &&
      factor < 1 && magnification <= (show3d.value ? .74 : 1.08)) {
    wheelLockedUntil = performance.now() + 480
    emit('overview')
  }
}
function wheelRegion(event, point) {
  const id = event.target.closest('.pin')?.dataset.site
  if (id) return areaOf(labels.value.find(place => place.id === id))
  return show3d.value ? nationalMap?.regionAt(point) : hit(point)
}
function resize() {
  width = root.value.clientWidth
  height = root.value.clientHeight
  small.value = width < 860
  const panel = root.value.parentElement.querySelector('.console')
  panelEdge = small.value || !panel ? 0 : panel.offsetLeft + panel.offsetWidth
  ratio = Math.min(devicePixelRatio, 2)
  for (const canvas of [base.value,traffic.value]) {
    canvas.width = width*ratio
    canvas.height = height*ratio
  }
  if (show3d.value) nationalMap?.resize(width, height, panelEdge)
  else fit(false)
}

function draw() {
  if (show3d.value) return
  const ctx = base.value.getContext('2d')
  const { x,y,k } = view.value
  ctx.setTransform(ratio,0,0,ratio,0,0)
  ctx.clearRect(0,0,width,height)
  ctx.save()
  ctx.translate(x,y)
  ctx.scale(k,k)
  if (terrain.naturalWidth) {
    ctx.save()
    ctx.clip(land)
    ctx.globalAlpha = .24
    ctx.drawImage(terrain,0,0)
    ctx.restore()
  }
  const detailed = props.focus && !props.region && tiles.draw(ctx,k)
  ctx.lineJoin = ctx.lineCap = 'round'
  for (const {path,region} of provinces) {
    ctx.fillStyle = region === hover ? mapHover
      : props.region && props.region !== region ? '#fbfcf6ab' : detailed ? '#ffffff16' : mapLand + 'ba'
    ctx.fill(path)
    ctx.lineWidth = (props.region === region ? 1.5 : .8)/k
    ctx.strokeStyle = props.region === region ? '#3d9329' : mapBoundary
    ctx.stroke(path)
  }
  ctx.strokeStyle = '#c8b99d99'
  ctx.lineWidth = Math.min(2,.7*k**.38)/k
  if (highways && !detailed) ctx.stroke(highways)
  for (const t of shown()) {
    const path = laneFor(t).path
    const outgoing = direction(t,props.selected) === '출고'
    ctx.lineWidth = (props.focus ? 6 : 3.8)/k
    ctx.strokeStyle = '#16341db5'
    ctx.stroke(path)
    ctx.lineWidth = (props.focus ? 3.5 : 1.9)/k
    ctx.strokeStyle = outgoing ? outbound : inbound
    ctx.stroke(path)
  }
  if (props.region) {
    for (const p of props.places) {
      if (labels.value.includes(p)) continue
      const [a,b] = siteFor(p)
      const radius = (p.id.startsWith('ST') ? 7 : p.id.startsWith('DC') ? 24 : 14)/k
      ctx.fillStyle = 'white'
      ctx.beginPath()
      ctx.arc(a,b,radius,0,Math.PI*2)
      ctx.fill()
      ctx.lineCap = 'butt'
      ctx.lineWidth = radius*.42
      const fill = Number.isFinite(p.utilization) ? Math.min(1,Math.max(0,p.utilization/100)) : 1
      ctx.strokeStyle = '#e1e9de'
      ctx.beginPath()
      ctx.arc(a,b,radius*.68,0,Math.PI*2)
      if (fill < 1) ctx.stroke()
      ctx.strokeStyle = palette[p.status] ?? palette['미집계']
      ctx.beginPath()
      ctx.arc(a,b,radius*.68,-Math.PI/2,Math.PI*(2*fill-.5))
      ctx.stroke()
      if (k >= 7 && p.status !== '정상') {
        ctx.fillStyle = '#121c30'
        ctx.font = 'bold ' + 11/k + 'px sans-serif'
        ctx.textAlign = 'center'
        ctx.fillText({'재고 부족':'↓','재고 과잉':'↑','배송 지연':'!'}[p.status] ?? '·', a, b+3.5/k)
      }
    }
  }
  ctx.restore()
  drawFleet()
}
function shown() {
  return props.region || props.focus || view.value.k > 1 || props.trips.length === 1
    ? props.trips : props.trips.filter(t => t.label !== '매장 배송')
}
let moving = []
function drawFleet() {
  const ctx = traffic.value.getContext('2d')
  ctx.setTransform(ratio,0,0,ratio,0,0)
  ctx.clearRect(0,0,width,height)
  const { x,y,k } = view.value
  moving = []
  if (nationalOverview.value) return
  const captions = []
  for (const t of shown()) {
    const lane = laneFor(t)
    if (!show3d.value && !props.focus && lane.length*k < 36) continue
    const seed = Number(t.vehicle.slice(3))
    const d = (props.progress ?? ((seed*.618 + elapsed/Math.max(8,lane.length/13)) % 1)) * lane.length
    const [a,b] = along(lane,d)
    const step = show3d.value ? 5 : 5/k
    const before = along(lane, Math.max(0,d-step))
    const after = along(lane, Math.min(lane.length,d+step))
    const project = show3d.value
      ? nationalMap?.projectPoint
      : ([u,v]) => ({ x: x+u*k, y: y+v*k })
    if (!project) continue
    const { x: px, y: py, visible } = project([a,b])
    if (visible === false) continue
    const from = project(before)
    const to = project(after)
    if (px < -40 || py < -40 || px > width+40 || py > height+40) continue
    moving.push({ px, py, t })
    ctx.save()
    ctx.translate(px,py)
    ctx.rotate(Math.atan2(to.y-from.y,to.x-from.x))
    if (props.focus) ctx.scale(1.5,1.5)
    const outgoing = direction(t,props.selected) === '출고'
    ctx.drawImage(sprites[Number(outgoing)],-18,-11,50,22)
    ctx.fillStyle = outgoing ? outbound : inbound
    ctx.beginPath()
    ctx.moveTo(18,0)
    ctx.lineTo(11,-5)
    ctx.lineTo(11,5)
    ctx.fill()
    ctx.restore()
    if (props.progress != null) continue
    ctx.save()
    ctx.translate(px,py)
    ctx.fillStyle = outgoing ? outbound : inbound
    ctx.beginPath()
    ctx.roundRect(-12,-24,24,16,4)
    ctx.fill()
    ctx.fillStyle = '#081521'
    ctx.font = 'bold 11px sans-serif'
    ctx.textAlign = 'center'
    ctx.fillText(outgoing ? '출' : '입',0,-12)
    if (show3d.value || k >= 3 || props.focus) {
      const caption = t.from.name + ' → ' + t.to.name
      ctx.font = '600 12px sans-serif'
      const w = ctx.measureText(caption).width + 16
      const left = px - w / 2
      if (left > panelEdge && left+w < width &&
          !captions.some(c => Math.abs(c.py-py)<52 && Math.abs(c.px-px)<(w+c.w)/2)) {
        captions.push({px,py,w})
        ctx.fillStyle = '#061323ed'
        ctx.beginPath()
        ctx.roundRect(-w/2,14,w,23,5)
        ctx.fill()
        ctx.fillStyle = '#fff'
        ctx.fillText(caption,0,30)
      }
    }
    ctx.restore()
  }
}
function play(now) {
  if (now-lastTime >= 32) {
    if (lastTime) elapsed += Math.min(100,now-lastTime) * props.speed/1000
    lastTime = now
    drawFleet()
  }
  frame = requestAnimationFrame(play)
}
function setPlayback() {
  cancelAnimationFrame(frame)
  lastTime = 0
  if (props.speed && !nationalOverview.value) frame = requestAnimationFrame(play)
}
const pointers = new Map()
let origin, dragged
function local(e) {
  const rect = root.value.getBoundingClientRect()
  return [e.clientX-rect.left,e.clientY-rect.top]
}
function distance(a,b) {
  return Math.hypot(a[0]-b[0],a[1]-b[1])
}
function down(e) {
  traffic.value.setPointerCapture(e.pointerId)
  origin = local(e)
  pointers.set(e.pointerId,origin)
  dragged = pointers.size > 1
}
function hit([a,b]) {
  const {x,y,k} = view.value
  const ctx = base.value.getContext('2d')
  return provinces.find(p => ctx.isPointInPath(p.path,(a-x)/k*ratio,(b-y)/k*ratio))?.region
}
function vehicleAt([x,y]) {
  return moving.find(m => Math.hypot(m.px-x,m.py-y)<12 ||
    (Math.abs(m.px-x)<12 && Math.abs(m.py-16-y)<9))?.t
}
const hoveredSite = shallowRef(null)
function siteAt([a,b]) {
  const {x,y,k} = view.value
  if (props.region) {
    let best = Infinity
    let target
    for (const p of props.places) {
      const [u,v] = siteFor(p)
      const d = Math.hypot(a-x-u*k,b-y-v*k)
      const radius = p.id.startsWith('ST') ? 7 : p.id.startsWith('DC') ? 24 : 14
      if (d <= radius && d < best) { best = d; target = p }
    }
    return target
  }
}
function drag(e) {
  const p = local(e)
  const prev = pointers.get(e.pointerId)
  if (!prev) {
    hoveredSite.value = siteAt(p)
    inspected.value = hoveredSite.value ? null : vehicleAt(p)
    const region = hit(p)
    if (hover !== region) { hover = region; draw() }
    return
  }
  if (distance(p,origin)>4) dragged = true
  pointers.set(e.pointerId,p)
  const other = [...pointers.values()].find(v => v !== p)
  if (other) zoom(distance(p,other)/Math.max(1,distance(prev,other)),other,false)
  else if (dragged) {
    const {x,y,k} = view.value
    move({ x:x+p[0]-prev[0], y:y+p[1]-prev[1], k },false)
  }
}
function up(e) {
  pointers.delete(e.pointerId)
  if (dragged || e.type === 'pointercancel') return
  const [a,b] = local(e)
  const target = siteAt([a,b])
  if (target) return emit('select',target.id)
  const car = vehicleAt([a,b])
  if (car) return emit('track',car)
  const region = hit([a,b])
  if (region && region !== props.region) emit('region',region)
}
watch(() => props.region, () => {
  hover = null
  wheelLockedUntil = Math.max(wheelLockedUntil, performance.now() + 320)
  fit()
})
watch(() => props.progress, drawFleet)
watch(() => props.focus, () => fit())
watch(() => [props.places,props.trips,props.selected], () => {
  inspected.value = null
  hoveredSite.value = null
  nationalMap?.setRoutes(shown())
  draw()
})
watch(() => props.selected, p => {
  if (!p || !props.region || props.focus || p.id === props.region.hub) return
  if (show3d.value) {
    nationalMap?.fit(props.region, !reduced.matches, p)
    return
  }
  const [cx,cy] = center()
  const [a,b] = siteFor(p)
  const k = Math.max(view.value.k, p.id.startsWith('ST') ? 10 : 2)
  move({x:cx-a*k,y:cy-b*k,k})
})
watch(() => props.speed,setPlayback)
watch(nationalOverview, () => {
  inspected.value = null
  hoveredSite.value = null
  if (nationalOverview.value) drawFleet()
  setPlayback()
})
function onNationalError() {
  nationalError.value = true
}
function clickMap(region, point) {
  const vehicle = vehicleAt(point)
  if (vehicle) emit('track', vehicle)
  else if (region && region !== props.region) emit('region', region)
}
function disposeNationalMap() {
  nationalMap?.dispose()
  nationalMap = null
}
function updateRenderer() {
  if (show3d.value) {
    try {
      if (!nationalMap) {
        nationalMap = createNationalMap(nationalHost.value, () => {
          cameraRevision.value++
          drawFleet()
        }, clickMap, onNationalError)
        nationalMap.resize(width, height, panelEdge)
      }
      fit(false)
      nationalMap.setRoutes(shown())
    } catch (error) {
      console.error('National map WebGL initialization failed', error)
      onNationalError()
    }
  } else {
    if (nationalError.value) disposeNationalMap()
    fit(false)
  }
}
watch(show3d, updateRenderer, { flush: 'post' })
let mapLand, mapHover, mapBoundary
onMounted(() => {
  const styles = getComputedStyle(root.value)
  mapLand = styles.getPropertyValue('--map-land').trim() || '#e8f4d8'
  mapHover = styles.getPropertyValue('--map-hover').trim() || '#bce99d'
  mapBoundary = styles.getPropertyValue('--map-boundary').trim() || '#93b997'
  terrain.onload = draw
  terrain.onerror = () => { error.value = '지형 로드 실패 · 경계 지도 표시 중' }
  terrain.src = terrainUrl
  loadHighways(controller.signal).then(path => {
    if (!base.value) return
    highways = path
    draw()
  }).catch(() => {
    if (!controller.signal.aborted) error.value = '도로 배경 로드 실패 · 운송 경로만 표시 중'
  })
  resize()
  updateRenderer()
  observer = new ResizeObserver(resize)
  observer.observe(root.value)
  setPlayback()
})
onUnmounted(() => {
  disposeNationalMap()
  tiles.dispose()
  controller.abort()
  terrain.onload = terrain.onerror = null
  observer.disconnect()
  cancelAnimationFrame(frame)
  cancelAnimationFrame(transition)
})
defineExpose({fit})
</script>

<template>
  <div ref="root" class="atlas" @wheel.capture="wheel">
    <canvas ref="base" />
    <div v-show="show3d" ref="nationalHost" class="national-stage"
      @pointermove="inspected = vehicleAt(local($event))" @pointerleave="inspected = null" />
    <canvas ref="traffic" :class="{'fleet-overlay':show3d}" :aria-hidden="show3d" aria-label="물류 지도. 권역과 거점은 목록에서도 선택할 수 있습니다."
      @pointerdown="down" @pointermove="drag" @pointerup="up" @pointercancel="up"
      @pointerleave="hover=null; inspected=null; hoveredSite=null; draw()" />
    <button v-for="p in labels" :key="p.id" :data-site="p.id" :style="{...locate(p), '--state':palette[p.status], '--ring':ring(p)}" :aria-label="describe(p)" :title="region ? describe(p) : undefined"
      :class="['pin',p.id,{donut:progress == null,detail:region || focus, chosen:p.id===selected?.id && region, store:p.id.startsWith('ST'), depot:!p.id.startsWith('DC') && !p.id.startsWith('ST')}]"
      @click="emit('select',p.id)">
      <svg viewBox="0 0 24 24" width="24" height="24" fill="currentColor" aria-hidden="true">
        <path d="M2 8 12 2 22 8V21H18V10H6V21H2ZM8 12H16V14H8ZM8 16H16V18H8ZM8 20H16V22H8Z"/>
      </svg>
      <span v-if="summaries.has(p.id)" class="summary">
        <b>{{areaOf(p).name}}</b>거점 {{summaries.get(p.id).total}}곳
        <strong>{{p.name}} · {{p.status}}</strong>
        <em v-for="(count,status) in summaries.get(p.id).counts" :key="status" :style="{'--state':palette[status]}">
          {{status}} <strong>{{count}}곳</strong>
        </em>
      </span>
      <span v-else-if="focus || !region || p.id===selected?.id || p.id===region?.hub || places.length===1"><b v-if="!region">{{areaOf(p).name}}</b>{{p.name}}<em>{{p.status}} {{quantities?.has(p.id) ? "· "+quantities.get(p.id)+"개" : ""}}</em>
        <template v-if="progress == null && Number.isFinite(p.utilization)">적재율 {{Math.round(p.utilization)}}%</template>
      </span>
    </button>
    <div v-if="hoveredSite" class="site-info" :style="locate(hoveredSite)">
      {{hoveredSite.name}} <b :data-status="hoveredSite.status">{{hoveredSite.status}}</b>
      <span v-if="Number.isFinite(hoveredSite.utilization)"> · 적재율 {{Math.round(hoveredSite.utilization)}}%</span>
      <span v-if="quantities?.has(hoveredSite.id)"> · {{quantities.get(hoveredSite.id)}}개</span>
    </div>
    <div v-if="highlighted && progress == null" class="route-info">
      <b>{{direction(highlighted,selected)}} · {{highlighted.vehicle}}</b>
      {{highlighted.from.name}} → {{highlighted.to.name}}
    </div>
    <div class="nav-tools">
      <div v-if="nationalOverview && !nationalError" class="view-switch" role="group" aria-label="지도 보기 방식">
        <button :aria-pressed="mode === '3d'" @click="mode = '3d'">3D</button>
        <button :aria-pressed="mode === '2d'" @click="mode = '2d'">2D</button>
      </div>
      <svg v-if="!show3d" viewBox="0 0 44 58" width="42" aria-label="북쪽">
        <text x="22" y="12" text-anchor="middle" fill="#1b482a" font-size="12" font-weight="800">N</text>
        <circle cx="22" cy="37" r="19" stroke="#ffffff77" fill="#08172488"/>
        <path fill="#ff8768" d="M22 18 29 42 22 38 15 42Z"/><path fill="white" d="M22 54 28 43 22 40 16 43Z"/>
      </svg>
      <button aria-label="확대" @click="zoom(1.5)">+</button>
      <button aria-label="축소" @click="zoom(1/1.5)">−</button>
      <button aria-label="지도 위치 초기화" @click="fit()">
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2">
          <circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="2"/><path d="M12 0V5M12 19V24M0 12H5M19 12H24"/>
        </svg>
      </button>
    </div>
    <small v-if="nationalError && !focus && progress == null" role="alert">WebGL로 3D 지도를 열 수 없어 2D 지도를 표시합니다.</small>
    <small v-else-if="error && !show3d" role="alert">{{error}}</small>
  </div>
</template>

<style scoped>
.site-info {position:absolute;z-index:3;pointer-events:none;transform:translate(-50%,calc(-100% - 14px));background:white;color:#203727;box-shadow:0 3px 16px #192b1929;font-size:13px;border-radius:6px;padding:9px;white-space:nowrap}
.route-info {position:absolute;bottom:27px;left:60%;transform:translateX(-50%);padding:12px;background:white;color:#203727;border-radius:8px;pointer-events:none;z-index:2;font-size:14px;width:max-content;max-width:45%}
.route-info b {color:#226419;margin-right:8px}
@media(max-width:859px){.route-info{left:50%;max-width:92%}}
.atlas, canvas {position:absolute;inset:0;width:100%;height:100%;overflow:hidden}
.atlas::after {content:'';position:absolute;inset:0;pointer-events:none;background:linear-gradient(#a3eaff0a 1px,transparent 1px),linear-gradient(90deg,#a3eaff0a 1px,transparent 1px);background-size:64px 64px;box-shadow:inset 0 0 90px #8aa59522}
canvas {touch-action:none;cursor:grab}
canvas:active {cursor:grabbing}
.atlas .pin {position:absolute;display:grid;place-items:center;width:31px;height:31px;padding:0;border:2px solid #172417;border-radius:50%;background:#ceff59;color:#132119;box-shadow:0 0 0 4px #ccff5566,0 3px 8px #001a;transform:translate(-50%,-50%)}
.atlas .pin:hover,.atlas .pin:focus-visible {background:white;z-index:2}
.pin span {position:absolute;top:50%;left:var(--gap,70px);transform:translateY(-50%);background:#fffffffa;color:#23382c;padding:6px 11px;border-radius:5px;white-space:nowrap;font-size:12px;text-align:left;box-shadow:0 3px 12px #14331f20;border:1px solid #e1e9de}
.pin span::before {content:'';position:absolute;right:100%;top:50%;height:1px;width:calc(var(--gap,70px) - 27px);background:#638660}
.pin b {display:block;color:#245026;font-size:15px}
.pin:is(.DC-01,.DC-03,.DC-05,.DC-06) span {left:auto;right:var(--gap,70px)}
.pin:is(.DC-01,.DC-03,.DC-05,.DC-06) span::before {left:100%}
.pin.DC-01 {--gap:116px}
.pin.DC-01:not(.detail) span {transform:translateY(-88%)}
.pin.DC-01:not(.detail) span::before {top:88%}
.pin.DC-05:not(.detail) span {transform:translateY(-20%)}
.pin.DC-05:not(.detail) span::before {top:20%}
.pin.DC-05 {--gap:129px}
.pin.DC-04 {--gap:136px}
.pin.DC-06 {--gap:55px}
.pin.detail {--gap:38px}
.pin.detail.chosen {z-index:1}
.atlas .pin.depot {background:#6af5f5;box-shadow:0 0 0 3px #6af5f566}
.atlas .pin.store {background:#ff9879;box-shadow:0 0 0 3px #ff987966}
.atlas .pin.pin {background:var(--state);box-shadow:0 0 0 3px white,0 2px 12px #13221455;color:#091827}
.pin em::before {content:'';display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:4px;background:var(--state)}
.pin em {display:block;color:#324735;font-style:normal;font-size:12px;font-weight:700}
.atlas .pin.donut {width:46px;height:46px;border:0;background:var(--ring);box-shadow:0 0 0 2px white,0 3px 10px #13221455}
.donut::before {content:'';position:absolute;inset:17%;background:white;border-radius:50%}
.donut svg {position:relative}
.atlas .pin.donut.detail {--gap:54px}
.donut span::before {width:calc(var(--gap,70px) - 46px)}
.summary>strong,.pin .summary em {display:none}
.pin:is(:hover,:focus-visible) .summary>strong {display:block;padding:5px 0;border-bottom:1px solid #e1e9de}
.pin:is(:hover,:focus-visible) .summary em {display:flex;align-items:center;gap:4px;margin:6px 0}
.summary em strong {margin-left:auto;font-variant-numeric:tabular-nums}
.atlas .pin.donut:is(:hover,:focus-visible) {z-index:3}
.pin.DC-06.donut:not(.detail):is(:hover,:focus-visible) span {transform:translateY(-90%)}
.pin.DC-06.donut:not(.detail):is(:hover,:focus-visible) span::before {top:90%}
.pin.DC-01.donut:is(:hover,:focus-visible) .summary {transform:translateY(-50%)}
.pin.DC-01.donut:is(:hover,:focus-visible) .summary::before {top:50%}
.nav-tools {position:absolute;right:24px;top:25px;display:grid;gap:4px}
.nav-tools svg {margin-bottom:14px}
.nav-tools button {width:42px;height:42px;padding:0;background:white;border:1px solid #d3dfd4;font-size:22px;display:grid;place-items:center}
.nav-tools button svg {margin:0}
.atlas small {position:absolute;right:10px;bottom:50px;color:#8f2132;background:white}
.national-stage {position:absolute;inset:0;background:var(--map-water,#deeff0)}
.fleet-overlay {pointer-events:none}
.national-stage :deep(canvas) {display:block;width:100%;height:100%;touch-action:none;cursor:grab}
.national-stage :deep(canvas:active) {cursor:grabbing}
.view-switch {display:grid;gap:4px;margin-bottom:10px}
.nav-tools .view-switch button {font-size:13px;font-weight:800}
.nav-tools .view-switch button[aria-pressed="true"] {background:var(--lime);color:#13330c}
@media(prefers-reduced-motion:reduce) {
  .atlas .pin {transition:none}
}
.atlas .pin.donut {width:56px;height:56px}
.atlas .pin.donut.detail {--gap:64px}
.donut span::before {width:max(0px,calc(var(--gap,70px) - 56px))}
@media(max-height:785px),(min-width:860px) and (max-width:1090px) {
  .atlas .pin {--gap:65px}
  .atlas .pin.donut {width:46px;height:46px}
  .donut span::before {width:max(0px,calc(var(--gap,65px) - 46px))}
  .pin span {font-size:11px;padding:4px 7px}
  .pin b {font-size:13px}
}
@media(max-width:859px){
  .nav-tools {right:8px;top:10px}
  .nav-tools>svg {display:none}
  .nav-tools button {width:32px;height:33px;font-size:18px}
  .atlas .pin {--gap:38px;width:23px;height:23px}
  .atlas .pin.donut {width:40px;height:40px}
  .donut span::before {display:none}
  .pin.donut .summary>strong {font-size:10px}
  .pin svg {width:18px}
  .pin span {font-size:10px;padding:3px 6px}
  .pin b {font-size:12px}
  .pin:not(.detail) span {font-size:0}
  .pin:not(.detail) em {font-size:10px}
  .pin.DC-02 span {top:-19px}
  .pin.DC-02 span::before {display:none}
}
.atlas .pin.donut.detail:not(.depot,.store) {z-index:2}
.atlas .pin.donut.detail.depot {width:28px;height:28px;--gap:34px}
.atlas .pin.donut.detail.store {width:14px;height:14px;--gap:21px}
.atlas .pin.donut.detail:is(:hover,:focus-visible) {z-index:3}
.pin.donut.detail.depot svg {width:14px;height:14px}
.pin.donut.detail.store svg {display:none}
.pin.donut.detail.depot span::before {width:calc(var(--gap) - 14px)}
.pin.donut.detail.store span::before {width:calc(var(--gap) - 7px)}
</style>
