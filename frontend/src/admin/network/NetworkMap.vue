<script setup>
import { computed, ref } from 'vue'
import { positions } from './routes'

const props = defineProps(['places', 'trips', 'selected'])
defineEmits(['select'])
const zoom = ref(1)
const view = computed(() => {
  const [x,y] = positions[props.selected.id]
  const w = 500 / zoom.value
  const h = 420 / zoom.value
  return [Math.max(60,Math.min(560-w,x-w/2)), Math.max(0,Math.min(420-h,y-h/2)), w, h].join(' ')
})
function path(trip) {
  const [x,y] = positions[trip.from.id]
  const [endX,endY] = positions[trip.to.id]
  return 'M' + x + ' ' + y + ' Q' + ((x+endX)/2+14) + ' ' + ((y+endY)/2-18) + ' ' + endX + ' ' + endY
}
const left = ['WH-01','ST-01','DC-03','ST-02','HB-01']
</script>

<template>
  <div class="map">
    <svg :viewBox="view" aria-label="대한민국 물류 거점과 운송 경로 개략도">
      <path class="land" d="M180 43L210 50 229 28 259 32 278 21 320 25 361 5 373 39 395 71 426 103 442 130 448 165 443 198 453 224 445 247 454 252 432 279 411 297 396 293 383 310 366 302 356 316 341 305 322 320 309 310 294 339 282 326 260 350 244 341 220 357 215 335 192 340 209 309 199 291 215 282 207 256 224 232 215 217 232 208 205 198 214 178 185 158 205 133 225 140 236 119 218 111 223 91 199 83 206 67Z M190 394Q225 365 257 379Q253 399 207 405Z"/>
      <path class="boundary" d="M278 21L282 54 316 80 309 122 345 143 393 123 442 130M225 140L264 133 309 122M345 143L321 169 336 202 301 221 315 257 294 279 309 310M215 217L254 209 301 221M207 256L251 266 294 279M315 257L366 245 392 253 445 247M236 119L265 102 282 54"/>
      <g class="sea"><text x="96" y="207">서해</text><text x="505" y="155">동해</text><text x="328" y="373">남해</text></g>
      <g v-for="trip in trips" :key="trip.vehicle">
        <path :d="path(trip)" fill="none" stroke="#5287e9" stroke-width="2" stroke-dasharray="5 3"/>
        <g class="truck">
          <title>{{ trip.vehicle }} · {{ trip.from.name }} → {{ trip.to.name }}</title>
          <circle r="9" fill="#183c77"/>
          <path fill="white" d="M-6 -4H1V2H-6ZM2 -2H4L6 0V2H2Z"/>
          <circle cx="-3" cy="3" r="1.3" fill="white"/><circle cx="4" cy="3" r="1.3" fill="white"/>
          <animateMotion :path="path(trip)" dur="14s" begin="-7s" repeatCount="indefinite"/>
        </g>
      </g>
      <g v-for="place in places" :key="place.id" :transform="'translate('+positions[place.id]+')'"
        class="pin" role="button" tabindex="0" :aria-label="place.name+' '+place.status"
        @click="$emit('select',place)" @keydown.enter="$emit('select',place)" @keydown.space.prevent="$emit('select',place)">
        <circle v-if="selected.id === place.id" r="18" fill="#2764ee33" stroke="#2465ef"/>
        <circle r="10" :fill="{'정상':'#098a79','주의':'#ee9915','위험':'#e74a5d'}[place.status]" stroke="white" stroke-width="3"/>
        <text :x="left.includes(place.id)?-17:17" :y="place.id==='DC-01'?17:5"
          :text-anchor="left.includes(place.id)?'end':'start'">{{ place.name }}</text>
      </g>
    </svg>
    <div class="controls">
      <button aria-label="확대" :disabled="zoom>=2" @click="zoom+=0.5">+</button>
      <button aria-label="축소" :disabled="zoom<=1" @click="zoom-=0.5">−</button>
    </div>
    <small>거점 위치 개략도</small>
  </div>
</template>

<style scoped>
.map { position:relative; background-color:#e6f1fc; background-image:radial-gradient(#c6dbf1 1px,transparent 1px); background-size:17px 17px }
svg { width:100%; height:clamp(420px,52vh,540px); display:block }
@media(max-width:600px){ svg { height:350px } .map { overflow:hidden } }
.land { fill:#fafdff; stroke:#abc4da; stroke-width:1.5 }
.boundary { fill:none; stroke:#d4e1ec; stroke-width:1.5 }
.sea { font-size:13px; letter-spacing:6px; fill:#7594b2 }
.pin { cursor:pointer }
.pin text { font-size:14px; fill:#193353; font-weight:700; stroke:white; stroke-width:4px; paint-order:stroke }
.pin:hover text { fill:#235cda }
.controls { position:absolute; right:16px; bottom:16px; display:grid; gap:4px }
.controls button { font-size:19px; padding:2px 11px }
button:disabled { opacity:.5 }
small { position:absolute; bottom:14px; left:16px }
@media(prefers-reduced-motion:reduce){ .truck { display:none } }
</style>
