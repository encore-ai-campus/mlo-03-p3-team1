<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import 'leaflet/dist/leaflet.css'

const props = defineProps({
  store: { type: Object, default: null },
  userLocation: { type: Object, default: null },
  userLocationAddress: { type: String, default: '' },
  focusRequest: { type: Number, default: 0 },
})

const host = ref(null)
let map
let L
let userMarker
let storeMarker

function popupCard(title, description, kind) {
  const card = document.createElement('div')
  card.className = `storeMapPopup storeMapPopup--${kind}`
  const heading = document.createElement('strong')
  heading.textContent = title
  const address = document.createElement('span')
  address.textContent = description
  card.append(heading, address)
  return card
}

function makeMarkerIcon(kind) {
  return L.divIcon({
    className: 'storeMapPinHost',
    html: `<span class="storeMapPin storeMapPin--${kind}"></span>`,
    iconSize: [26, 34],
    iconAnchor: [13, 32],
    popupAnchor: [0, -29],
  })
}

function updateMarkers() {
  if (!map) return
  userMarker?.remove()
  storeMarker?.remove()
  userMarker = null
  storeMarker = null
  const bounds = []

  if (props.userLocation && Number.isFinite(Number(props.userLocation.lat)) && Number.isFinite(Number(props.userLocation.lon))) {
    const point = [Number(props.userLocation.lat), Number(props.userLocation.lon)]
    userMarker = L.marker(point, { icon: makeMarkerIcon('user') }).addTo(map)
      .bindPopup(popupCard('내 위치', props.userLocationAddress || '동 단위 주소를 확인하고 있어요.', 'user'))
    bounds.push(point)
  }

  if (props.store && Number.isFinite(Number(props.store.lat)) && Number.isFinite(Number(props.store.lon))) {
    const point = [Number(props.store.lat), Number(props.store.lon)]
    storeMarker = L.marker(point, { icon: makeMarkerIcon('store') }).addTo(map)
      .bindPopup(popupCard(props.store.displayName, props.store.address || '주소 정보가 없습니다.', 'store'))
    bounds.push(point)
  }

  if (props.focusRequest && storeMarker) {
    map.setView(storeMarker.getLatLng(), 16)
    storeMarker.openPopup()
  } else if (bounds.length > 1) {
    map.fitBounds(bounds, { padding: [48, 48], maxZoom: 15 })
  } else if (bounds.length === 1) {
    map.setView(bounds[0], 16)
  }
}

onMounted(async () => {
  const leaflet = await import('leaflet')
  if (!host.value) return
  L = leaflet.default
  map = L.map(host.value, { scrollWheelZoom: false }).setView([37.5665, 126.978], 12)
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map)
  updateMarkers()
  requestAnimationFrame(() => map?.invalidateSize())
})

watch(() => [props.store, props.userLocation, props.userLocationAddress, props.focusRequest], updateMarkers, { deep: true })
onBeforeUnmount(() => {
  map?.remove()
  map = undefined
})
</script>

<template>
  <div ref="host" class="storeLocationMapCanvas" role="application" aria-label="현재 위치와 매장 위치 지도"></div>
</template>
