// SPDX-License-Identifier: LicenseRef-Summer-Platform-Restriction-1.1
// Copyright (c) 2026 宋夏天Dazzle
// 作者全平台ID：宋夏天Dazzle；公众号：送你整个夏天
// Source: https://github.com/songsummer920-dazzle/three-scope-map-skill
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { laneFor, project, siteFor } from './cartography'
import korea from './korea.json' with { type: 'json' }
import { regionForFeature } from './routes'
import terrainUrl from './terrain.webp'
import { createFuiMapSideGradientMaterial } from './three_scope_map/fui_map_side_material'

const depth = .34
const [originX, originY] = project([127.85, 36])
const scale = 260

function toMap([x, y], z = depth) {
  return new THREE.Vector3((x - originX) / scale, (originY - y) / scale, z)
}

// Adapted from the template's makeShape and applyMapTerrainUv routines.
function makeShape(rings) {
  const [outer, ...holes] = rings.map(ring => ring.map(coordinate => {
    const { x, y } = toMap(project(coordinate))
    return new THREE.Vector2(x, y)
  }))
  const shape = new THREE.Shape(outer)
  shape.holes = holes.map(hole => new THREE.Path(hole))
  return shape
}

export function createNationalMap(host, onRender, onRegion, onError) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  const canvas = renderer.domElement
  canvas.setAttribute('aria-label', '대한민국 3D 물류 지도')
  host.append(canvas)
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
  const styles = getComputedStyle(host)
  const landColor = styles.getPropertyValue('--map-land').trim()
  const hoverColor = styles.getPropertyValue('--map-hover').trim()
  const boundaryColor = styles.getPropertyValue('--map-boundary').trim()
  const routeColor = styles.getPropertyValue('--lime').trim()

  const scene = new THREE.Scene()
  const camera = new THREE.PerspectiveCamera(37, 1, .1, 100)
  camera.up.set(0, 0, 1)
  const controls = new OrbitControls(camera, canvas)
  controls.enablePan = false
  controls.minDistance = 4
  controls.maxDistance = 25
  controls.maxPolarAngle = Math.PI / 2.8
  controls.minPolarAngle = .08
  const texture = new THREE.Texture()
  texture.colorSpace = THREE.SRGBColorSpace
  const side = createFuiMapSideGradientMaterial({
    accent: boundaryColor, sideMid: '#6f9d70', sideBottom: '#487049',
  }, 1, depth, 0)
  const edge = new THREE.LineBasicMaterial({ color: boundaryColor })
  const routeLines = new THREE.LineSegments(new THREE.BufferGeometry(),
    new THREE.LineBasicMaterial({ color: routeColor, transparent: true, opacity: .8 }))
  scene.add(routeLines)
  const regions = korea.features.map(feature => {
    const polygons = feature.geometry.type === 'Polygon'
      ? [feature.geometry.coordinates] : feature.geometry.coordinates
    const shapes = polygons.map(makeShape)
    const body = new THREE.ExtrudeGeometry(shapes, { depth, bevelEnabled: false })
    body.groups = body.groups.filter(group => group.materialIndex === 1)
    const top = new THREE.ShapeGeometry(shapes)
    top.translate(0, 0, depth)
    const surface = new THREE.MeshBasicMaterial({ color: landColor })
    const mesh = new THREE.Mesh(top, surface)
    mesh.userData.region = regionForFeature(feature)
    const outline = []
    for (const polygon of polygons) {
      for (const ring of polygon) {
        for (let i = 0; i < ring.length; i++) {
          outline.push(toMap(project(ring[i]), depth + .002),
            toMap(project(ring[(i + 1) % ring.length]), depth + .002))
        }
      }
    }
    scene.add(new THREE.Mesh(body, [surface, side]), mesh,
      new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(outline), edge))
    return mesh
  })

  let disposed = false
  let width = 0
  let height = 0
  let fitDistance = 16
  const image = new Image()
  image.onload = () => {
    // Match the translucent relief drawn by the regional canvas.
    const relief = document.createElement('canvas')
    relief.width = image.naturalWidth
    relief.height = image.naturalHeight
    const context = relief.getContext('2d')
    context.fillStyle = '#fff'
    context.fillRect(0, 0, relief.width, relief.height)
    context.globalAlpha = .24
    context.drawImage(image, 0, 0)
    texture.image = relief
    texture.needsUpdate = true
    for (const { geometry, material } of regions) {
      const positions = geometry.attributes.position
      const uv = geometry.attributes.uv
      for (let i = 0; i < uv.count; i++) {
        uv.setXY(i, (positions.getX(i) * scale + originX) / image.naturalWidth,
          1 - (originY - positions.getY(i) * scale) / image.naturalHeight)
      }
      uv.needsUpdate = true
      material.map = texture
      material.needsUpdate = true
    }
    render()
  }
  image.src = terrainUrl

  function render() {
    if (disposed || !width || !height) return
    renderer.render(scene, camera)
    onRender()
  }

  function reset() {
    controls.target.set(0, -.4, depth)
    camera.position.set(0, -.48, .88).normalize().multiplyScalar(fitDistance).add(controls.target)
    controls.update()
    render()
  }

  const ray = new THREE.Raycaster()
  let start
  let hovered
  function setRay([x, y]) {
    ray.setFromCamera(new THREE.Vector2(2 * x / width - 1, 1 - 2 * y / height), camera)
  }

  function pick(point) {
    setRay(point)
    return ray.intersectObjects(regions)[0]?.object
  }
  function pointer(event) {
    const { left, top } = canvas.getBoundingClientRect()
    return [event.clientX - left, event.clientY - top]
  }
  function highlight(mesh) {
    if (hovered === mesh) return
    hovered?.material.color.set(landColor)
    hovered = mesh
    hovered?.material.color.set(hoverColor)
    render()
  }

  canvas.addEventListener('pointerdown', event => {
    start = event.isPrimary && event.button === 0 ? [event.clientX, event.clientY] : null
    highlight(null)
  })
  canvas.addEventListener('pointermove', event => {
    if (start && Math.hypot(event.clientX - start[0], event.clientY - start[1]) > 5) start = null
    if (!event.buttons && event.pointerType === 'mouse') highlight(pick(pointer(event)))
  })
  canvas.addEventListener('pointerleave', () => highlight(null))
  canvas.addEventListener('pointercancel', () => { start = null })
  canvas.addEventListener('pointerup', event => {
    const region = start && event.isPrimary && pick(pointer(event))?.userData.region
    start = null
    if (region) onRegion(region)
  })
  canvas.addEventListener('webglcontextlost', onError)
  controls.addEventListener('change', render)

  return {
    resize(w, h, panelEdge) {
      if (!w || !h) return
      width = w
      height = h
      renderer.setSize(w, h)
      camera.setViewOffset(w, h, -panelEdge / 2, 0, w, h)
      const usableAspect = Math.max(.2, (w - panelEdge) / h)
      fitDistance = Math.min(25, Math.max(16, 7 / usableAspect))
      reset()
    },
    reset,
    regionAt(point) {
      return pick(point)?.userData.region
    },
    setRoutes(trips) {
      const segments = []
      for (const trip of trips) {
        const { points } = laneFor(trip)
        for (let i = 1; i < points.length; i++) {
          segments.push(toMap(points[i - 1], depth + .012), toMap(points[i], depth + .012))
        }
      }
      routeLines.geometry.dispose()
      routeLines.geometry = new THREE.BufferGeometry().setFromPoints(segments)
      render()
    },
    zoom(factor, point) {
      const offset = camera.position.clone().sub(controls.target)
      const previous = offset.length()
      const distance = THREE.MathUtils.clamp(previous / factor, controls.minDistance, controls.maxDistance)
      if (point && distance < previous) {
        setRay(point)
        const plane = new THREE.Plane(new THREE.Vector3(0, 0, 1), -depth)
        const anchor = ray.ray.intersectPlane(plane, new THREE.Vector3())
        if (anchor) controls.target.lerp(anchor, 1 - distance / previous)
      }
      camera.position.copy(controls.target).add(offset.setLength(distance))
      controls.update()
      render()
      return fitDistance / distance
    },
    locate(place) {
      const projected = toMap(siteFor(place), depth + .02).project(camera)
      const visible = projected.z >= -1 && projected.z <= 1 &&
        Math.abs(projected.x) <= 1 && Math.abs(projected.y) <= 1
      return {
        visibility: visible ? 'visible' : 'hidden',
        left: `${(projected.x + 1) * width / 2}px`,
        top: `${(1 - projected.y) * height / 2}px`,
      }
    },
    dispose() {
      disposed = true
      image.onload = null
      canvas.removeEventListener('webglcontextlost', onError)
      controls.dispose()
      scene.traverse(object => object.geometry?.dispose())
      for (const { material } of regions) material.dispose()
      texture.dispose()
      routeLines.material.dispose()
      edge.dispose()
      side.dispose()
      renderer.dispose()
      canvas.remove()
    },
  }
}
