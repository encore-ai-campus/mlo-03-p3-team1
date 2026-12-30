import * as T from 'three'
import { KitBuilder } from '../.kit/src/game/kit/builder'
import { C } from '../.kit/src/game/kit/palette'
import { kitTemplate } from '../.kit/src/game/kit/kitAssets'
import { mountKit, paint, poster, sign } from './art'
import { available, side, type Display } from './layout'

const lime = 0xb6da39
const milk = 0xfffaf2
const charcoal = 0x33383c

// Each package stands on the shelf at y=0, with its label facing +Z.
function bottle(k: KitBuilder, shape: number, color: number, cap: number) {
  switch (shape) {
    case 0:
      k.slab(0.137, 0.239, 0.124, color, 0, 0, 0)
      k.slab(0.139, 0.037, 0.126, cap, 0, 0.196, 0)
      k.box(0.098, 0.062, 0.003, milk, 0, 0.115, 0.063)
      k.box(0.067, 0.009, 0.004, color, 0, 0.118, 0.065)
      break
    case 1:
      k.lathe(
        [
          [0.038, 0],
          [0.06, 0.02],
          [0.061, 0.14],
          [0.045, 0.167],
          [0.027, 0.17],
        ],
        8,
        color,
      )
      k.cyl(0.034, 0.034, 0.04, 8, cap, 0, 0.19)
      k.cyl(0.015, 0.019, 0.049, 8, milk, 0, 0.235)
      k.box(0.073, 0.06, 0.01, milk, 0, 0.081, 0.052)
      break
    case 2:
      k.cyl(0.071, 0.071, 0.084, 10, color, 0, 0.042)
      k.cyl(0.073, 0.073, 0.036, 10, cap, 0, 0.102)
      k.cyl(0.073, 0.073, 0.009, 10, C.light, 0, 0.082)
      break
    case 3:
      k.cyl(0.042, 0.04, 0.041, 8, cap, 0, 0.021)
      k.cyl(0.072, 0.042, 0.187, 8, color, 0, 0.135)
      k.box(0.137, 0.013, 0.055, color, 0, 0.228, 0)
      k.box(0.063, 0.041, 0.007, milk, 0, 0.145, 0.056, -0.15)
      break
    case 4:
      k.cyl(0.055, 0.055, 0.188, 8, color, 0, 0.094)
      k.cyl(0.038, 0.039, 0.023, 8, cap, 0, 0.2)
      k.cyl(0.014, 0.014, 0.035, 6, cap, 0, 0.226)
      k.box(0.087, 0.015, 0.032, cap, 0.025, 0.247, 0)
      k.cyl(0.056, 0.056, 0.055, 8, milk, 0, 0.089)
      break
    default:
      k.cyl(0.041, 0.041, 0.123, 8, cap, 0, 0.062)
      k.cyl(0.035, 0.035, 0.047, 8, C.amber, 0, 0.145)
      k.cyl(0.027, 0.03, 0.06, 8, color, 0, 0.195)
  }
}

type Facing = { first:KitBuilder; extra:KitBuilder }

function rack(group: T.Group, display: Display, facings:Facing[]) {
  const wall = display.kind === 'wall'
  const length = display.angle ? display.d : display.w
  const depth = display.angle ? display.w : display.d
  const half = depth / 2
  const levels = wall ? 6 : 5
  const interval = wall ? 0.35 : 0.32
  const height = wall ? 0.19 + levels * interval : 1.71
  const accent = display.colors[0]
  const tint = display.colors[1]

  if (!wall) {
    const module = kitTemplate('shelf_module').parts[0]
    const modules = new T.InstancedMesh(module.geometry, module.material, 12)
    const span = (length - 0.16) / 6
    for (let i = 0; i < 12; i++) {
      const face = i < 6 ? 1 : -1
      const transform = new T.Matrix4().makeScale((face * span) / 0.6, 1, (face * half) / 0.345)
      transform.setPosition(((i % 6) - 2.5) * span, 0, (face * half) / 2)
      modules.setMatrixAt(i, transform)
    }
    modules.castShadow = modules.receiveShadow = true
    group.add(modules)
  }
  paint(group, (k) => {
    if (wall) {
      k.slab(length - 0.12, 0.125, depth - 0.09, C.dark, 0, 0, 0)
      k.slab(length, 0.115, depth, C.panel, 0, 0.104, 0)
      k.slab(length - 0.08, height - 0.16, 0.08, 0x909596, 0, 0.13, -half + 0.047)
    }
    for (const edge of [-1, 1]) {
      const offset = edge * (length / 2 - 0.04)
      k.slab(0.08, height - 0.11, depth, C.white, offset, 0.14, 0)
      k.slab(0.018, height - 0.18, depth * 0.89, charcoal, offset + edge * 0.045, 0.16, 0)
    }
    k.slab(length + 0.04, 0.062, depth + 0.035, C.white, 0, height, 0)
    if (!wall) {
      k.slab(length - 0.05, 0.06, depth - 0.02, accent, 0, height + 0.055, 0)
      k.slab(length - 0.05, 0.22, 0.09, charcoal, 0, height + 0.11, 0)
      k.slab(length - 0.05, 0.028, 0.096, lime, 0, height + 0.32, 0)
    } else {
      k.slab(length, 0.39, depth, charcoal, 0, height + 0.052, 0)
      k.slab(length, 0.038, depth + 0.01, lime, 0, height + 0.43, 0, 'glow')
    }

    const faces = wall ? [0] : [0, Math.PI]
    for (const rotation of faces)
      k.at(0, 0, 0, rotation, (b) => {
        const n = Math.floor((length - 0.28) / 0.188)
        for (let row = 0; row < levels; row++) {
          const y = (wall ? 0.19 : 0.105) + row * interval
          if (wall) b.box(length - 0.08, 0.041, half, C.white, 0, y, half / 2)
          b.box(length - 0.09, 0.058, 0.014, wall ? C.dark : tint, 0, y, half + 0.005)
          b.box(length - 0.1, 0.012, 0.018, 0xfff5d8, 0, y + 0.03, half + 0.006, 0, 0, 0, 'glow')
          for (let col = 0; col < n; col++) {
            const x = (col - (n - 1) / 2) * ((length - 0.23) / n)
            const block = Math.floor(col / 4)
            const shape = display.code === 'I01' && row % 2 === 1 ? 5 : (block + row + display.poster) % 5
            const color = display.colors[(block + row) % 4]
            const lid = (row + block) % 3 ? milk : charcoal
            const scale = 0.92 + ((block * 7 + row) % 3) * 0.056
            const facing = facings[Math.floor(col * facings.length/n)]
            const packages = (col+row)%3 === 0 ? facing.extra : facing.first
            packages.at(0,0,0,rotation, stock=>{
              stock.at(x, y + 0.021, half - 0.13, 0, (p) => bottle(p, shape, color, lid), 0, 0, scale)
              if (row === levels - 1 || wall)
                stock.slab(
                0.142,
                shape === 2 ? 0.11 : 0.209,
                0.105,
                block % 2 ? color : milk,
                x,
                y + 0.022,
                half - 0.286,
                )
            })
            if (col % 2 === 0) {
              b.box(0.151, 0.046, 0.008, col % 6 === 0 ? 0xffed77 : milk, x, y, half + 0.018)
              b.box(0.068, 0.01, 0.005, C.dark, x - 0.02, y, half + 0.024)
            }
          }
        }
      })
  })
  if (wall) {
    sign(group, display.title, length - 0.65, 0.32, 0, height + 0.24, half + 0.004)
  } else {
    for (const edge of [-1, 1]) {
      sign(
        group,
        display.title,
        length - 0.6,
        0.217,
        0,
        height + 0.214,
        edge * 0.048,
        '#fff',
        edge === 1 ? 0 : Math.PI,
      )
      poster(group, display.poster, edge * (length / 2 + 0.018), height * 0.55, 0, 0.86, 1.23, edge * side)
    }
  }
}

function promo(group: T.Group, display: Display,facings:Facing[]) {
  paint(group, (k) => {
    k.cyl(0.97, 0.97, 0.1, 32, charcoal, 0, 0.05)
    k.cyl(1.08, 1.08, 0.55, 32, lime, 0, 0.37)
    for (let j = 0; j < 48; j++)
      k.at(0, 0, 0, (j * Math.PI) / 24, (b) => b.box(0.026, 0.52, 0.025, 0x92b932, 0, 0.36, 1.079))
    k.cyl(1.13, 1.13, 0.085, 32, milk, 0, 0.675)
    k.cyl(0.76, 0.76, 0.27, 32, 0xaadb80, 0, 0.848)
    k.cyl(0.795, 0.795, 0.055, 32, milk, 0, 1)
    k.cyl(0.395, 0.395, 0.3, 24, lime, 0, 1.17)
    k.cyl(0.44, 0.44, 0.055, 24, milk, 0, 1.33)
    for (const [y, r, n] of [
      [0.72, 0.93, 24],
      [1.03, 0.61, 15],
      [1.36, 0.255, 6],
    ]) {
      for (let i = 0; i < n; i++) {
        const facing=facings[i%facings.length]
        const packages = i%3===0 ? facing.extra : facing.first
        packages.at(0, 0, 0, (i * 2 * Math.PI) / n, (b) => {
          b.at(0, y, r, 0, (p) => bottle(p, i % 3 === 0 ? 0 : 1, display.colors[i % 4], milk), 0, 0, 1.14)
        })
      }
    }
    k.cyl(0.028, 0.028, 1.05, 8, C.dark, 0, 1.78, 0)
    k.cyl(0.525, 0.525, 0.1, 32, lime, 0, 2.23, 0, side)
    k.cyl(0.471, 0.471, 0.11, 32, charcoal, 0, 2.23, 0, side)
  })
  for (const dir of [1, -1]) {
    sign(group, '올영', 0.72, 0.35, 0, 2.39, 0.06 * dir, '#fff', dir === 1 ? 0 : Math.PI)
    sign(group, 'PICK', 0.74, 0.35, 0, 2.085, 0.06 * dir, '#d2f957', dir === 1 ? 0 : Math.PI)
  }
}

export function buildFixture(display: Display) {
  const group = new T.Group()
  group.name = display.code
  group.position.set(display.x, 0, display.z)
  group.rotation.y = display.angle
  const facings=display.items.map(()=>({first:new KitBuilder(),extra:new KitBuilder()}))
  if (display.kind === 'round') promo(group, display,facings)
  else rack(group, display,facings)
  const stock = facings.map(({first,extra},i)=>{
    const core=new T.Group(), overflow=new T.Group()
    mountKit(core,first)
    mountKit(overflow,extra)
    // The renderer caches static shadows. A sold-out item must not leave a silhouette.
    for(const pack of [...core.children,...overflow.children]) pack.castShadow=false
    group.add(core,overflow)
    return {core,overflow,item:display.items[i]}
  })
  function refresh(){
    for(const {core,overflow,item} of stock){
      core.visible=available(item)>0
      overflow.visible=available(item)>10
    }
  }
  return {model:group,refresh}
}
