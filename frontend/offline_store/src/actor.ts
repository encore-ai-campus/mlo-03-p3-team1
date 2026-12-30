import * as THREE from 'three'
import { castsShadow, receivesShadow } from '../.kit/src/game/kit/palette'
import { BODY_BASE_Y, FOOT_REST, HAND_REST, personParts, type PersonPiece, type Recolor } from '../.kit/src/game/kit/people'

function mesh(piece: PersonPiece) {
  const part = new THREE.Mesh(piece.geometry, piece.material)
  part.castShadow = castsShadow(piece.kind)
  part.receiveShadow = receivesShadow(piece.kind)
  return part
}

export function createActor(variant: 'merchA' | 'merchB' | 'driver' = 'merchB', colors:Recolor = []) {
  const parts = personParts(variant,colors)
  const root = new THREE.Group()
  const body = new THREE.Group()
  const hands = parts.hands.map(mesh)
  const feet = parts.feet.map(mesh)
  body.add(...parts.body.map(mesh))
  body.position.y = BODY_BASE_Y
  root.add(body, ...hands, ...feet)
  for (let i = 0; i < 2; i++) {
    hands[i].position.copy(HAND_REST[i])
    feet[i].position.copy(FOOT_REST[i])
  }
  root.scale.setScalar(1.58 / new THREE.Box3().setFromObject(root, true).max.y)

  let time = 0
  let phase = 0
  const target = new THREE.Vector3()
  function animate(dt: number, speed: number, reach = 0) {
    time += dt
    phase += Math.min(speed * 5.2, 15) * dt
    const moving = speed > 0.15
    const running = speed > 3.4
    const stride = running ? 0.3 : 0.24
    const swing = Math.sin(phase) * stride
    const lift = Math.cos(phase) * stride
    const bob = moving ? Math.abs(lift) * 0.12 : Math.sin(time * 2.1) * 0.006
    const blend = Math.min(1, dt * 14)
    const lerp = THREE.MathUtils.lerp
    body.position.y = lerp(body.position.y, BODY_BASE_Y + bob, blend)
    body.rotation.x = lerp(body.rotation.x, moving ? (running ? 0.12 : 0.03) : 0, blend)
    body.rotation.y = lerp(body.rotation.y, moving ? swing * 0.25 : 0, blend)

    for (let i = 0; i < 2; i++) {
      const side = i === 0 ? -1 : 1
      if (moving) target.set(side * 0.15, Math.max(0, -side * lift) * 0.35, 0.06 - side * swing)
      else target.copy(FOOT_REST[i])
      feet[i].position.lerp(target, blend)
      if (moving) target.set(side * 0.42, 0.44, 0.06 + side * swing * 1.1)
      else {
        target.copy(HAND_REST[i])
        target.y += Math.sin(time * 1.3 + i) * 0.01
      }
      target.y += bob
      if(i===0) {
        target.z += reach * .48
        target.y += reach * .44
      }
      hands[i].position.lerp(target, blend)
    }
  }
  return { root, animate, hands }
}
