import { Shopping } from './shopping'
import { operations } from './operations'
import { createWorld } from './world'
import { displays, nearestDisplay, type Display } from './layout'
import { defaultStoreScene, loadStoreScene, sceneDimensions, storeSizes } from './store_scene'

const id = (key: string) => document.getElementById(key)!
const canvas = document.querySelector('canvas')!
const panel = document.querySelector('aside')!
const dialog = document.querySelector('dialog')!
const loading = id('loading')

async function start() {
  const storeCode = new URLSearchParams(location.search).get('warehouse_id')
  let scene = defaultStoreScene
  let unavailable = false
  if (storeCode) {
    try {
      scene = await loadStoreScene(storeCode)
    } catch {
      unavailable = true
      scene = { ...defaultStoreScene, running: false }
    }
    showScene()
  }
  const shop = new Shopping(displays, Math.random, storeCode ? scene.visitor_count : undefined)
  const world = await createWorld(canvas, shop, [], storeSizes[scene.size].scale)
  const live=operations(shop,inspect)

  function showScene() {
    const summary = id('sceneSummary')
    summary.textContent = storeSizes[scene.size].label + ' · ' + sceneDimensions(scene.size)
      + ' · 가상 방문 고객 ' + scene.visitor_count + '명'
      + (scene.running ? '' : ' · 시뮬레이션 중지')
      + (unavailable ? ' · 기본 설정' : '')
    summary.hidden = false
  }

  if (storeCode) {
    const code = storeCode
    let refreshing = false
    async function refreshScene() {
      if (document.hidden || refreshing) return
      refreshing = true
      try {
        const next = await loadStoreScene(code)
        if (next.size !== scene.size) {
          location.reload()
          return
        }
        if (next.visitor_count === scene.visitor_count && next.running === scene.running && !unavailable) return
        unavailable = false
        scene = next
        shop.setCustomerCount(scene.visitor_count)
        showScene()
      } catch {
        // Keep the last confirmed settings while a request fails.
      } finally {
        refreshing = false
      }
    }
    window.setInterval(refreshScene, 10_000)
    document.addEventListener('visibilitychange', refreshScene)
  }
  const keys = new Set<string>()
  let selected: Display | undefined
  let near: Display | undefined
  let hover: Display | undefined
  const stick = { x: 0, z: 0 }
  const knob = id('joystick').firstElementChild as HTMLElement
  function release() {
    keys.clear()
    stick.x = stick.z = 0
    knob.style.transform = ''
  }
  function clearHover() {
    hover = undefined
    id('hover').hidden = true
    canvas.style.cursor = ''
    world.select(selected)
  }
  function update() {
    document.body.classList.toggle('walk', world.mode === 'follow')
    for (const mode of ['overview', 'follow', 'outside'])
      id(mode).setAttribute('aria-pressed', String(world.mode === mode))
    id('catalog').setAttribute('aria-expanded', String(!panel.hidden && id('report').hidden))
    id('activity').setAttribute('aria-expanded',String(!panel.hidden && !id('report').hidden))
    clearHover()
  }
  function close() {
    panel.hidden = true
    id('report').hidden = id('stock').hidden = true
    selected = undefined
    update()
  }
  function report(alerts:boolean) {
    if(!panel.hidden && !id('report').hidden)return close()
    release()
    selected=undefined
    id('stock').hidden=id('list').hidden=true
    panel.hidden=id('report').hidden=false
    live.tab(alerts)
    panel.scrollTop=0
    update()
  }
  id('activity').onclick=()=>report(false)
  document.querySelector<HTMLButtonElement>('.reportLink')!.onclick=()=>report(true)
  function toggleList() {
    if (!panel.hidden && !id('list').hidden) return close()
    id('report').hidden=true
    release()
    selected = undefined
    panel.hidden = id('list').hidden = false
    id('stock').hidden = true
    panel.scrollTop = 0
    update()
  }
  function inspect(display: Display) {
    release()
    selected = display
    panel.hidden = id('stock').hidden = false
    id('list').hidden = id('report').hidden = true
    id('zone').textContent = display.code + '  /  ' + display.title
    id('title').textContent = display.name
    live.showStock(display)
    panel.scrollTop = 0
    update()
  }
  for (const display of displays) {
    const button = document.createElement('button')
    const badge = document.createElement('b')
    badge.textContent = display.code
    badge.style.background = '#' + display.colors[0].toString(16) + '55'
    const next = document.createElement('span')
    next.textContent = '›'
    button.append(badge, display.name, next)
    button.onclick = () => inspect(display)
    button.onmouseenter = () => world.select(display)
    button.onmouseleave = () => world.select(selected)
    id('zones').append(button)
  }
  id('total').textContent = String(displays.length)
  id('catalog').onclick = toggleList
  id('visit').onclick = () => {
    if (selected) world.visit(selected)
    close()
  }
  id('closePanel').onclick = close
  id('interact').onclick = () => {
    if (near) inspect(near)
  }
  for (const mode of ['overview', 'follow', 'outside'] as const) {
    id(mode).onclick = () => {
      world.setMode(mode)
      release()
      close()
    }
  }
  id('in').onclick = () => world.magnify(0.205)
  id('out').onclick = () => world.magnify(-0.205)
  id('resetView').onclick = () => {
    world.reset()
    release()
    close()
  }
  id('help').onclick = () => {
    release()
    dialog.showModal()
  }
  if (!document.fullscreenEnabled) id('expandView').hidden = true
  id('expandView').onclick = async () => {
    if (document.fullscreenElement) await document.exitFullscreen()
    else await document.documentElement.requestFullscreen()
  }

  let drag: { x: number; y: number; fromX: number; fromY: number; pointer: number; moved: boolean } | undefined
  canvas.onpointerdown = (e) => {
    if (drag) return
    canvas.focus({ preventScroll: true })
    canvas.setPointerCapture(e.pointerId)
    drag = { x: e.clientX, y: e.clientY, fromX: e.clientX, fromY: e.clientY, pointer: e.pointerId, moved: false }
    clearHover()
  }
  canvas.onpointermove = (e) => {
    if (drag) {
      if (e.pointerId !== drag.pointer) return
      if (Math.hypot(e.clientX - drag.fromX, e.clientY - drag.fromY) > 4) drag.moved = true
      if (drag.moved) world.rotate(e.clientX - drag.x, e.clientY - drag.y)
      drag.x = e.clientX
      drag.y = e.clientY
    } else if (e.pointerType === 'mouse' && panel.hidden && world.mode === 'overview') {
      const found = world.pick(e.clientX, e.clientY)
      if (!found) {
        if (hover) clearHover()
        return
      }
      hover = found
      world.select(found)
      canvas.style.cursor = 'pointer'
      const tip = id('hover')
      tip.textContent = found.code + ' · ' + found.name
      tip.hidden = false
      tip.style.left = Math.max(88, Math.min(innerWidth - 88, e.clientX)) + 'px'
      tip.style.top = Math.max(62, e.clientY) + 'px'
    }
  }
  canvas.onpointerleave = clearHover
  canvas.onlostpointercapture = () => {
    drag = undefined
  }
  canvas.onpointerup = (e) => {
    if (!drag || drag.pointer !== e.pointerId) return
    if (!drag.moved) {
      const hit = world.pick(e.clientX, e.clientY)
      if (hit) inspect(hit)
      else close()
    }
    drag = undefined
  }
  canvas.onwheel = (e) => {
    if (window.self !== window.top && document.activeElement !== canvas) return
    e.preventDefault()
    clearHover()
    world.magnify(-Math.sign(e.deltaY) * 0.13)
  }
  const joystick = id('joystick')
  joystick.onpointerdown = (e) => joystick.setPointerCapture(e.pointerId)
  joystick.onpointermove = (e) => {
    if (!joystick.hasPointerCapture(e.pointerId)) return
    const rect = joystick.getBoundingClientRect()
    const x = e.clientX - rect.left - rect.width / 2,
      z = e.clientY - rect.top - rect.height / 2
    const scale = Math.max(31, Math.hypot(x, z))
    stick.x = x / scale
    stick.z = z / scale
    knob.style.transform = 'translate(' + stick.x * 31 + 'px,' + stick.z * 31 + 'px)'
  }
  joystick.onlostpointercapture = release
  window.addEventListener('blur', release)
  window.addEventListener('keyup', (e) => keys.delete(e.code))
  window.addEventListener('keydown', (e) => {
    if (dialog.open || e.ctrlKey || e.metaKey || e.altKey) return
    if (e.code.startsWith('Arrow')) e.preventDefault()
    if (e.repeat) return
    switch (e.code) {
      case 'Escape':
        close()
        break
      case 'KeyM':
        toggleList()
        break
      case 'KeyV':
        world.setMode(world.mode === 'follow' ? 'overview' : 'follow')
        close()
        break
      case 'KeyE':
        if (!panel.hidden) close()
        else if (near) inspect(near)
        break
      case 'Equal':
        world.magnify(0.205)
        break
      case 'Minus':
        world.magnify(-0.205)
        break
      default:
        keys.add(e.code)
    }
  })
  const pressed = (a: string, b: string) => Number(keys.has(a) || keys.has(b))
  let last = performance.now()
  function frame(t: number) {
    const dt = Math.min(0.08, (t - last) / 1000)
    last = t
    if (!dialog.open && panel.hidden) {
      const right = pressed('KeyD', 'ArrowRight') - pressed('KeyA', 'ArrowLeft') + stick.x
      const down = pressed('KeyS', 'ArrowDown') - pressed('KeyW', 'ArrowUp') + stick.z
      if (right || down) {
        if (hover) clearHover()
        if (world.mode === 'outside') {
          world.setMode('follow')
          update()
        }
      }
      world.step(dt, right, down, !!pressed('ShiftLeft', 'ShiftRight'))
      const next = world.mode === 'outside' ? undefined : nearestDisplay(world.position)
      if (next !== near) {
        near = next
        id('interact').textContent = near ? near.name + ' · 재고 확인 (E)' : ''
      }
    }
    id('interact').hidden = !near || !panel.hidden || dialog.open
    world.render(t, live.tick(dialog.open || !scene.running ? 0 : dt))
    requestAnimationFrame(frame)
  }
  frame(last)
  loading.hidden = true
}

start().catch((error) => {
  console.error(error)
  loading.textContent = '매장을 열 수 없습니다. WebGL 2 지원과 에셋 로딩을 확인한 후 새로고침해 주세요.'
})
