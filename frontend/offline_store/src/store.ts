import * as T from 'three'
import { C } from '../.kit/src/game/kit/palette'
import { brand, paint, poster, prop, shadow, sign } from './art'
import { baskets, bench, cart, counter, depth, displays, plants, side, width } from './layout'
import { buildFixture } from './fixtures'

const olive = 0xb3d433
const ivory = 0xf8f7f0
const ink = 0x303738

function building(root: T.Group) {
  const back = new T.Group()
  const left = new T.Group()
  root.add(back, left)
  paint(root, (k) => {
    k.box(width + 0.44, 0.28, depth + 0.44, ink, 0, -0.37, 0)
    k.box(width + 0.48, 0.11, depth + 0.48, olive, 0, -0.232, 0)
    k.box(width + 0.5, 0.16, depth + 0.5, ivory, 0, -0.11, 0)
    k.box(width, 0.03, depth, 0xbebcb5, 0, -0.019, 0)
    for (let x = -8; x < 8; x++)
      for (let z = -6; z < 6; z++) {
        const color = [0xeae7e1, 0xe6e4dd, 0xedeae4][Math.abs(x * 3 + z * 7 + x * z) % 3]
        k.box(0.99, 0.024, 0.99, color, x + 0.5, -0.012, z + 0.5)
      }
    k.box(3.15, 0.018, 1.06, ink, 0, 0.01, 5.34)
    k.box(3.12, 0.02, 0.035, olive, 0, 0.01, 5.82)
  })
  brand(root, 2.02, 0, 0.025, 5.34, true).rotation.x = -side
  paint(back, (k) => {
    k.box(16.45, 3.95, 0.22, ivory, -0.015, 1.975, -6.1)
    k.box(16.49, 0.1, 0.36, ink, 0, 3.96, -6.08)
    k.box(16.46, 0.1, 0.26, olive, 0, 3.83, -6.07)
    for (const x of [-2.34, 2.715]) k.box(0.99, 3.62, 0.2, ink, x, 1.85, -5.88)
    for (const x of [-7.585, 7.884]) k.box(0.23, 3.75, 0.24, C.light, x, 1.875, -5.9)
    for (const x of [-4.97, 0.2, 5.45]) k.box(3.92, 0.046, 0.24, 0xfff5d4, x, 2.816, -5.27, 0, 0, 0, 'glow')
    for (let i = 0; i < 9; i++) k.box(0.08, 0.9, 0.06, olive, 4.72 + i * 0.31, 3.25, -5.97, 0, 0, -0.42)
  })
  for (const [x, id] of [
    [-2.34, 0],
    [2.715, 1],
  ])
    poster(back, id, x, 1.9, -5.77, 0.895, 3.35)
  brand(back, 3.7, 0.2, 3.28, -5.96)
  sign(back, 'HEALTH & BEAUTY', 3.64, 0.335, -5.065, 3.27, -5.97, '#434a49')
  paint(left, (k) => {
    k.box(0.22, 3.95, 12.22, ivory, -8.1, 1.975, 0.075)
    k.box(0.36, 0.1, 12.36, ink, -8.08, 3.96, 0.045)
    k.box(0.26, 0.1, 12.29, olive, -8.07, 3.83, 0.05)
    k.box(0.18, 3.74, 4.24, olive, -7.89, 1.87, 3.865)
    k.box(0.12, 0.75, 2.64, ink, -7.74, 2.73, 3.78)
    for (let j = 0; j < 27; j++) k.box(0.06, 2, 0.04, 0x95b42b, -7.78, 1, 1.84 + 0.155 * j)
    k.box(0.42, 0.81, 3.32, ivory, -7.55, 0.405, 3.67)
    k.box(0.47, 0.06, 3.4, C.dark, -7.53, 0.84, 3.67)
  })
  sign(left, 'CHECK OUT', 2.45, 0.43, -7.671, 2.745, 3.78, '#ffffff', side)
  sign(left, 'BEAUTY   STUDIO', 4.45, 0.47, -7.975, 3.27, -1.74, '#373e40', side)
  prop(left, 'signExit', -7.775, 3.18, 5.36, side, 0.83)
  for (const z of [-4.67, 1.22, 2.49, 4.95]) prop(left, 'lampWall', -7.97, 3.01, z, side, 0.88)
  const front = glazing(root, 6, 0, 7, true)
  const right = glazing(root, 8, -side, 5, false)
  const ceiling = new T.Group()
  paint(ceiling, (k) => {
    k.box(16.52, 0.16, 12.58, C.panel, 0, 4.03, 0)
    k.box(16.36, 0.25, 0.27, ink, 0, 3.83, 6)
    k.box(0.27, 0.25, 12.15, ink, 8, 3.83, 0)
    for (let z = -6; z <= 6; z += 1.5) k.box(16.46, 0.03, 0.03, C.light, 0, 4.115, z)
    for (let x = -7; x < 8; x += 2) {
      k.box(0.18, 0.11, 12, C.light, x, 3.85, 0)
      k.box(0.095, 0.045, 12, 0xfffff4, x, 3.77, 0, 0, 0, 0, 'glow')
    }
    for (let z = -5; z <= 5; z += 2.5) k.box(16, 0.1, 0.092, ivory, 0, 3.86, z)
  })
  // The floor stays visible in the cutaway so customers can walk across the entrance.
  paint(root, (k) => {
    k.box(16.51, 0.47, 2.06, ink, 0, -0.275, 7.28)
    for (let i = 0; i < 10; i++) k.box(1.635, 0.065, 2.07, C.panel, (i - 4.5) * 1.65, -0.033, 7.28)
    k.box(16.49, 0.085, 0.1, olive, 0, -0.12, 8.3)
    k.box(3, 0.028, 1.38, ink, 0, 0.015, 7)
  })
  sign(root, 'WELCOME', 1.7, 0.38, 0, 0.034, 7).rotation.x = -side
  const porch = new T.Group()
  paint(porch, (k) => {
    k.box(16.48, 0.14, 0.76, ink, 0, 2.72, 6.28)
    k.box(16.48, 0.044, 0.78, olive, 0, 2.77, 6.285)
    for (const x of [-7.2, 7.2]) {
      k.box(0.84, 2.18, 0.11, ink, x, 1.28, 6.16)
      k.box(0.93, 0.2, 0.34, C.dark, x, 0.1, 6.24)
    }
    for (const x of [-1.19, 1.19]) k.box(0.12, 2.63, 0.27, ink, x, 1.315, 6.1)
  })
  poster(porch, 2, -7.2, 1.29, 6.22, 0.77, 2.06)
  poster(porch, 3, 7.2, 1.29, 6.22, 0.77, 2.06)
  for (const x of [-5.95, -1.8, 1.8, 5.95]) {
    shadow(porch, x, 6.81, 1, 1, 0.25, true)
    prop(porch, 'plant', x, 0, 6.81, 0.33, 1.05)
  }
  root.add(ceiling, porch)
  return { back, left, front, right, ceiling, porch }
}

function glazing(root: T.Group, distance: number, angle: number, n: number, door: boolean) {
  const facade = new T.Group()
  facade.rotation.y = angle
  const length = door ? width : depth
  const step = length / n
  const offset = door ? distance : -distance
  for (let i = 0; i < n; i++) {
    if (door && i === 3) continue
    const frame = prop(facade, 'storefront', -length / 2 + (i + 0.5) * step, 0, offset)
    frame.scale.x = step / 2.275
  }
  paint(facade, (k) => {
    for (let i = 0; i <= n; i++) k.box(0.087, 2.7, 0.12, C.dark, -length / 2 + i * step, 1.35, offset)
    k.box(length, 0.97, 0.12, ivory, 0, 3.18, offset)
    k.box(length, 0.12, 0.15, olive, 0, 3.65, offset)
    if (door) k.box(step, 0.53, 0.1, ink, 0, 2.44, offset)
  })
  if (door) {
    brand(facade, 4.7, 0, 3.2, offset + 0.07)
    sign(facade, 'HEALTH & BEAUTY', 2.4, 0.24, -5.95, 3.2, offset + 0.07, '#414944')
    sign(facade, 'EXIT', 1.4, 0.36, 0, 2.44, offset - 0.057, '#fff', Math.PI)
  }
  root.add(facade)
  return facade
}

function checkout(root: T.Group) {
  const group = new T.Group()
  group.position.set(counter.x, 0, counter.z)
  group.rotation.y = side
  root.add(group)
  paint(group, (k) => {
    k.box(3.27, 0.13, 0.89, C.dark, 0, 0.065, 0)
    k.box(3.42, 0.76, 0.94, ivory, 0, 0.49, 0)
    k.box(3.45, 0.065, 1.02, ink, 0, 0.9, 0)
    k.box(3.42, 0.064, 0.96, olive, 0, 0.824, 0)
    k.box(3.42, 0.5, 0.025, olive, 0, 0.45, 0.475)
    for (const x of [-0.84, 0.84]) {
      k.box(0.115, 0.055, 0.12, C.black, x - 0.4, 0.966, 0.1)
      k.cyl(0.018, 0.03, 0.11, 8, C.dark, x - 0.4, 1.038, 0.1)
    }
  })
  brand(group, 1.9, 0, 0.46, 0.49)
  for (const x of [-0.84, 0.84]) {
    prop(group, 'terminal', x, 0.934, -0.107, 0, 1.27)
    prop(group, 'card_reader', x + 0.335, 0.934, 0.298, 0, 1.42)
    prop(group, 'scanner', x - 0.4, 1.105, 0.1)
  }
  prop(group, 'merchA', 0, 0, -1.075, 0, 0.91)
  prop(group, 'printer', 1.09, 0.87, -1.755, 0, 0.63)
  prop(group, 'cartonOpen', -1.04, 0.87, -1.75, 0, 0.64)
  shadow(root, counter.x, counter.z, counter.w, counter.d)
}

export function buildStore(scene: T.Object3D) {
  const root = new T.Group()
  scene.add(root)
  const walls = building(root)
  checkout(root)
  for (const [x, z] of plants) {
    prop(root, 'plant', x, 0, z, 0.25, 1.22)
    shadow(root, x, z, 0.82, 0.82)
  }
  prop(root, 'bench', bench.x, 0, bench.z, side)
  shadow(root, bench.x, bench.z, bench.w, bench.d)
  prop(root, 'pickCart', cart.x, 0, cart.z)
  prop(root, 'carton', cart.x, 0.235, cart.z, 0, 0.87)
  prop(root, 'cartonWhite', cart.x, 0.635, cart.z + 0.19, 0, 0.92)
  prop(root, 'cartonOpen', cart.x, 0.635, cart.z - 0.21, 0, 0.61)
  shadow(root, cart.x, cart.z, cart.w, cart.d)
  for (let n = 0; n < 4; n++) prop(root, 'binGreen', baskets.x, n * 0.116, baskets.z, 0, 0.78)
  shadow(root, baskets.x, baskets.z, baskets.w, baskets.d)
  const fixtures = displays.map((display) => {
    shadow(root, display.x, display.z, display.w, display.d, 0.26, display.kind === 'round')
    const {model,refresh} = buildFixture(display)
    root.add(model)
    return { display, refresh }
  })
  return { walls, fixtures }
}
