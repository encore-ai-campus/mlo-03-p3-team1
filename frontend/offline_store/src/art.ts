import * as T from 'three'
import { KitBuilder } from '../.kit/src/game/kit/builder'
import { KIT_MAT, castsShadow, receivesShadow } from '../.kit/src/game/kit/palette'
import { kitObject } from '../.kit/src/game/kit/kitAssets'
import '../.kit/src/game/kit/custom'
import posterUrl from './beauty.png'

export function paint(parent: T.Object3D, draw: (kit: KitBuilder) => void) {
  const kit = new KitBuilder()
  draw(kit)
  mountKit(parent,kit)
}

export function mountKit(parent:T.Object3D, kit:KitBuilder) {
  for (const [kind, geometry] of Object.entries(kit.build())) {
    const mesh = new T.Mesh(geometry, KIT_MAT[kind as keyof typeof KIT_MAT])
    mesh.castShadow = castsShadow(kind)
    mesh.receiveShadow = receivesShadow(kind)
    parent.add(mesh)
  }
}

export function prop(parent: T.Object3D, id: string, x: number, y: number, z: number, ry = 0, scale = 1) {
  const object = kitObject(id)
  object.position.set(x, y, z)
  object.rotation.y = ry
  object.scale.setScalar(scale)
  parent.add(object)
  return object
}

const plane = new T.PlaneGeometry()
const labels = new Map<string, T.MeshBasicMaterial>()
const atlas = new Image()
export const loadPosters = () => {
  atlas.src = posterUrl
  return atlas.decode()
}

function decal(
  parent: T.Object3D,
  key: string,
  ratio: number,
  draw: (ctx: CanvasRenderingContext2D, w: number, h: number) => void,
) {
  let mat = labels.get(key)
  if (!mat) {
    const canvas = document.createElement('canvas')
    const w = (canvas.width = Math.round(768 * Math.min(1, ratio)))
    const h = (canvas.height = Math.round(768 / Math.max(1, ratio)))
    draw(canvas.getContext('2d')!, w, h)
    const map = new T.CanvasTexture(canvas)
    map.colorSpace = T.SRGBColorSpace
    map.anisotropy = 4
    mat = new T.MeshBasicMaterial({ map, transparent: true, depthWrite: false })
    labels.set(key, mat)
  }
  const mesh = new T.Mesh(plane, mat)
  parent.add(mesh)
  return mesh
}

export function sign(
  parent: T.Object3D,
  text: string,
  w: number,
  h: number,
  x: number,
  y: number,
  z: number,
  color = '#ffffff',
  angle = 0,
) {
  const mesh = decal(parent, text + color + w + h, w / h, (ctx, cw, ch) => {
    ctx.font = 'bold ' + Math.round(ch * 0.78) + 'px Arial, Malgun Gothic, sans-serif'
    ctx.fillStyle = color
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.fillText(text, cw / 2, ch * 0.55, cw * 0.97)
  })
  mesh.scale.set(w, h, 1)
  mesh.position.set(x, y, z)
  mesh.rotation.y = angle
  return mesh
}

export function brand(parent: T.Object3D, w: number, x: number, y: number, z: number, dark = false, angle = 0) {
  const mesh = decal(parent, 'brand' + dark, 6, (ctx, cw, ch) => {
    ctx.fillStyle = dark ? '#ffffff' : '#21262b'
    ctx.font = 'bold 90px Arial'
    ctx.textBaseline = 'middle'
    ctx.fillText('OLIVE', 2, ch * 0.55, cw * 0.36)
    ctx.fillText('YOUNG', cw * 0.57, ch * 0.55, cw * 0.43)
    ctx.strokeStyle = dark ? '#fff' : '#9fc520'
    ctx.lineWidth = 15
    ctx.beginPath()
    ctx.ellipse(cw * 0.465, ch * 0.5, 41, 53, 0.68, 0, Math.PI * 2)
    ctx.stroke()
    ctx.fillStyle = '#ff6536'
    ctx.beginPath()
    ctx.arc(cw * 0.485, ch * 0.36, 15, 0, Math.PI * 2)
    ctx.fill()
  })
  mesh.scale.set(w, w / 6, 1)
  mesh.position.set(x, y, z)
  mesh.rotation.y = angle
  return mesh
}

export function poster(
  parent: T.Object3D,
  id: number,
  x: number,
  y: number,
  z: number,
  w: number,
  h: number,
  angle = 0,
) {
  const mesh = decal(parent, 'poster' + id, 0.375, (ctx, cw, ch) => {
    const strip = atlas.width / 4
    ctx.drawImage(atlas, id * strip + 3, 0, strip - 6, atlas.height, 0, 0, cw, ch)
  })
  mesh.position.set(x, y, z)
  mesh.scale.set(w, h, 1)
  mesh.rotation.y = angle
  return mesh
}

export function shadow(
  parent: T.Object3D,
  x: number,
  z: number,
  w: number,
  d: number,
  opacity = 0.26,
  round = false,
) {
  const mesh = decal(parent, 'shadow' + opacity + round, 1, (ctx, size) => {
    ctx.filter = 'blur(46px)'
    ctx.fillStyle = 'rgba(24,35,41,' + opacity + ')'
    if (round) {
      ctx.arc(size / 2, size / 2, size * 0.29, 0, Math.PI * 2)
      ctx.fill()
    } else ctx.fillRect(size * 0.19, size * 0.19, size * 0.62, size * 0.62)
  })
  mesh.position.set(x, 0.008, z)
  mesh.rotation.x = -Math.PI / 2
  mesh.scale.set(w * 1.6, d * 1.6, 1)
  return mesh
}
