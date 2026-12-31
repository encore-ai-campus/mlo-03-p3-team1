import * as T from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { loadKit } from '../.kit/src/game/kit/kitAssets'
import { createActor } from './actor'
import { createCrowd } from './customers'
import type { Shopping } from './shopping'
import { loadPosters, shadow } from './art'
import { buildStore } from './store'
import { depth, entrance, obstacles, viewingSpot, width, type Display } from './layout'
import { move } from './motion'
import type { Visitor } from './visitors'

const modelUrls = import.meta.glob<string>('../.kit/models/*/*.glb', { eager: true, query: '?url', import: 'default' })

function modelUrl(category: string, id: string) {
  const url = modelUrls[`../.kit/models/${category}/${id}.glb`]
  if (!url) throw new Error(`매장 모델을 찾을 수 없습니다: ${category}/${id}`)
  return url
}

function lights(scene: T.Scene, renderer: T.WebGLRenderer, extent: number) {
  const pmrem = new T.PMREMGenerator(renderer)
  const room = new RoomEnvironment()
  scene.environment = pmrem.fromScene(room, 0.04).texture
  scene.environmentIntensity = 0.36
  room.dispose()
  pmrem.dispose()
  const sun = new T.DirectionalLight('#fff2dc', 1.78)
  sun.position.set(-6.6, 15, 7.2)
  sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048)
  Object.assign(sun.shadow.camera, { left: -extent, right: extent, top: extent, bottom: -extent, near: 1, far: 40 })
  sun.shadow.camera.updateProjectionMatrix()
  sun.shadow.bias = -0.00035
  sun.shadow.normalBias = 0.012
  scene.add(sun, new T.HemisphereLight('#e4efff', '#8b8f9a', 0.93))
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = T.PCFShadowMap
  renderer.shadowMap.autoUpdate = false
  renderer.shadowMap.needsUpdate = true
}

export async function createWorld(canvas: HTMLCanvasElement, shopping: Shopping | null, visitors: Visitor[], scale: number) {
  const renderer = new T.WebGLRenderer({ canvas, alpha: true, antialias: true })
  const scene = new T.Scene()
  await Promise.all([loadKit(undefined, modelUrl), loadPosters()])
  lights(scene, renderer, 11 * Math.max(1, scale))
  // Keep navigation and ray targets in the original floor coordinates.
  const floor = new T.Group()
  floor.scale.set(scale, 1, scale)
  scene.add(floor)
  const toFloor = new T.Matrix4().makeScale(1 / scale, 1, 1 / scale)
  const { walls, fixtures } = buildStore(floor)
  const crowd = createCrowd(floor, shopping?.customers ?? visitors, scale)
  const actor = createActor()
  const player = actor.root
  player.scale.x /= scale
  player.scale.z /= scale
  player.traverse((part) => {
    part.castShadow = false
  })
  const position = player.position
  const foot = shadow(floor, 0, 0, 0.87, 0.87, 0.35, true)
  const base = shadow(floor, 0, 0, width, depth, 0.28)
  base.position.y = -0.57
  const ring = new T.Mesh(new T.RingGeometry(0.48, 0.53, 40), new T.MeshBasicMaterial({ color: 0xc9fb3b }))
  ring.rotation.x = -Math.PI / 2
  const arrow = new T.Mesh(
    new T.ConeGeometry(0.155, 0.24, 4),
    new T.MeshStandardMaterial({ color: 0xc3f92c, emissive: 0x5c7900, flatShading: true }),
  )
  arrow.rotation.z = Math.PI
  arrow.castShadow = false
  floor.add(player, ring, arrow)
  const overhead = new T.OrthographicCamera(-1, 1, 1, -1, 0.05, 90)
  const follow = new T.PerspectiveCamera(56, 1, 0.04, 70)
  const origin = new T.Vector3(0, 1.76, 0)
  const focus = new T.Vector3()
  const ray = new T.Raycaster()
  const highlight = new T.Mesh(
    new T.BoxGeometry(),
    new T.MeshBasicMaterial({
      color: 0xc7fa49,
      opacity: 0.22,
      transparent: true,
      depthWrite: false,
    }),
  )
  floor.add(highlight)
  const targets = fixtures.map(({ display }) => {
    const box = new T.Box3()
    const h = display.kind === 'wall' ? 2.76 : display.kind === 'round' ? 1.35 : 2.06
    box.setFromCenterAndSize(new T.Vector3(display.x, h / 2, display.z), new T.Vector3(display.w, h, display.d))
    return { display, box }
  })
  const promo = fixtures.find((f) => f.display.kind === 'round')?.display
  const roundSign =
    promo &&
    new T.Box3().setFromCenterAndSize(new T.Vector3(promo.x, 2.23, promo.z), new T.Vector3(1.05, 1.05, 0.12))

  let mode: 'overview' | 'follow' | 'outside' = 'overview'
  let yaw = 0.53
  let pitch = 0.52
  let zoom = 1
  let distance = 3.35
  let aspect = 1
  let selected: Display | undefined
  const clamp = T.MathUtils.clamp
  function resize() {
    aspect = canvas.clientWidth / canvas.clientHeight
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.75))
    renderer.setSize(canvas.clientWidth, canvas.clientHeight, false)
    follow.aspect = aspect
    follow.updateProjectionMatrix()
  }
  window.addEventListener('resize', resize)
  resize()

  function setMode(value: typeof mode) {
    mode = value
    yaw = mode === 'follow' ? 0 : mode === 'outside' ? 0.27 : 0.53
    pitch = mode === 'follow' ? 0.245 : mode === 'outside' ? 0.185 : 0.52
    zoom = 1
    distance = 3.35
    if (mode === 'follow') player.rotation.y = Math.PI
  }
  function reset() {
    position.set(entrance.x, 0, entrance.z)
    player.rotation.y = 0.5
    setMode('overview')
  }
  reset()

  function visit(display: Display) {
    setMode('follow')
    const spot = viewingSpot(display)
    position.set(spot.x, 0, spot.z)
    yaw = spot.yaw
    pitch = 0.32
    distance = 1.65
    player.rotation.y = yaw + Math.PI
  }

  function rotate(dx: number, dy: number) {
    yaw -= dx * 0.006
    if (mode === 'outside') {
      yaw = clamp(yaw, -0.74, 0.95)
      pitch = clamp(pitch + dy * 0.005, 0.03, 0.45)
    } else pitch = clamp(pitch + dy * 0.005, mode === 'follow' ? -0.12 : 0.19, mode === 'follow' ? 0.94 : 1.36)
  }
  function magnify(amount: number) {
    if (mode === 'follow') distance = clamp(distance * Math.exp(-amount), 1.2, 6)
    else zoom = clamp(zoom * Math.exp(amount), 0.65, 3.6)
  }
  function step(dt: number, right: number, down: number, fast: boolean) {
    const speed = (fast ? 4.6 : 2.65) / (scale * Math.max(1, Math.hypot(right, down)))
    const dx = (Math.cos(yaw) * right + Math.sin(yaw) * down) * speed * dt
    const dz = (Math.cos(yaw) * down - Math.sin(yaw) * right) * speed * dt
    const oldX = position.x,
      oldZ = position.z
    move(position, dx, dz, obstacles, width, depth)
    if (dx || dz) {
      const delta = Math.atan2(dx, dz) - player.rotation.y
      player.rotation.y += Math.atan2(Math.sin(delta), Math.cos(delta)) * Math.min(1, dt * 16)
    }
    actor.animate(dt, scale * Math.hypot(position.x - oldX, position.z - oldZ) / Math.max(dt, 0.001))
  }

  function pick(clientX: number, clientY: number) {
    if (mode === 'outside') return
    ray.setFromCamera(
      new T.Vector2((clientX / canvas.clientWidth) * 2 - 1, 1 - (clientY / canvas.clientHeight) * 2),
      mode === 'follow' ? follow : overhead,
    )
    ray.ray.applyMatrix4(toFloor)
    let nearest: Display | undefined
    let best = Infinity
    const hit = new T.Vector3()
    for (const { display, box } of targets) {
      if (!ray.ray.intersectBox(box, hit)) continue
      const d = hit.distanceTo(ray.ray.origin)
      if (d < best) {
        nearest = display
        best = d
      }
    }
    if (roundSign && ray.ray.intersectBox(roundSign, hit) && hit.distanceTo(ray.ray.origin) < best) return promo
    return nearest
  }

  function select(display?: Display) {
    selected = display
    highlight.visible = Boolean(display)
    if (display) {
      const box = targets.find((t) => t.display === display)!.box
      box.getCenter(highlight.position)
      box.getSize(highlight.scale).addScalar(0.045)
    }
  }
  select()

  const direction = new T.Vector3()
  const hit = new T.Vector3()
  const shoulder = new T.Vector3()
  let stockVersion=-1
  function render(t: number,shopDt:number) {
    const version = shopping?.version ?? 0
    if(stockVersion!==version) {
      for (const fixture of fixtures) fixture.refresh()
      stockVersion=version
    }
    const walk = mode === 'follow'
    const exterior = mode === 'outside'
    const camera = walk ? follow : overhead
    direction.set(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch))
    if (walk) {
      focus.set(position.x, 1.47, position.z)
      // A clear line to the head alone can still put a rack across the lower half of the view.
      shoulder.set(position.x, 0.78, position.z)
      ray.set(shoulder, direction)
      let safe = distance
      for (const { box } of targets) {
        if (ray.ray.intersectBox(box, hit)) safe = Math.min(safe, Math.max(0.24, shoulder.distanceTo(hit) - 0.18))
      }
      player.visible = safe > 2.05
      camera.position.copy(focus).addScaledVector(direction, safe)
    } else {
      const w = (Math.abs(Math.cos(yaw)) * 16.6 + Math.abs(Math.sin(yaw)) * 12.6) * scale
      const h =
        (Math.abs(Math.sin(yaw)) * 16.6 + Math.abs(Math.cos(yaw)) * 12.6) * scale * Math.sin(pitch) +
        4.44 * Math.cos(pitch)
      const clearance = Math.min(0.4, (canvas.clientWidth <= 680 ? 225 : 178) / canvas.clientHeight)
      const fit = Math.max((w * 1.07) / aspect, h / (1 - clearance)) / zoom
      overhead.left = (-fit * aspect) / 2
      overhead.right = (fit * aspect) / 2
      overhead.top = fit / 2
      overhead.bottom = -fit / 2
      overhead.updateProjectionMatrix()
      focus.copy(origin)
      if (canvas.clientWidth <= 680) focus.y += fit * 0.044
      if (zoom > 1 && !exterior) {
        const center = selected ?? position
        focus.x = center.x
        focus.z = center.z
        focus.lerp(origin, 1 / zoom)
      }
      camera.position.copy(focus).addScaledVector(direction, 36)
      player.visible = true
    }
    walls.front.visible = exterior || (walk && camera.position.z < 5.94)
    walls.right.visible = exterior || (walk && camera.position.x < 7.94)
    walls.ceiling.visible = exterior || (walk && camera.position.y < 3.67)
    walls.porch.visible = exterior
    walls.left.visible = exterior || camera.position.x > -7.92
    walls.back.visible = exterior || camera.position.z > -5.93
    arrow.visible = ring.visible = mode === 'overview'
    foot.position.set(position.x, 0.026, position.z)
    ring.position.set(position.x, 0.028, position.z)
    arrow.position.set(position.x, 1.93 + Math.sin(t * 0.003) * 0.06, position.z)
    arrow.rotation.y = t * 0.0015
    crowd.sync(shopDt,position)
    crowd.frame(camera.position,mode==='overview')
    camera.position.x *= scale
    camera.position.z *= scale
    focus.x *= scale
    focus.z *= scale
    camera.lookAt(focus)
    renderer.render(scene, camera)
  }

  return {
    position,
    reset,
    setMode,
    visit,
    step,
    rotate,
    magnify,
    pick,
    select,
    render,
    get mode() {
      return mode
    },
  }
}
