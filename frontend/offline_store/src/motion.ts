export type Footprint = { x: number; z: number; w: number; d: number }

const radius = 0.29

function clearance(offset: number, size: number) {
  const gap = Math.max(0, Math.abs(offset) - size / 2)
  return gap >= radius - 1e-9 ? 0 : Math.sqrt(radius * radius - gap * gap)
}

function clip(from: number, to: number, center: number, size: number, margin: number) {
  if (!margin) return to
  const edge = size / 2 + margin
  if (from <= center - edge + 1e-9) return Math.min(to, center - edge)
  if (from >= center + edge - 1e-9) return Math.max(to, center + edge)
  return to
}

export function move(
  position: { x: number; z: number },
  dx: number,
  dz: number,
  obstacles: readonly Footprint[],
  width: number,
  depth: number,
) {
  const limitX = width / 2 - radius
  const limitZ = depth / 2 - radius
  // Keep diagonal travel close to the requested line even after a long frame.
  const steps = Math.ceil(Math.max(Math.abs(dx), Math.abs(dz)) / radius)
  for (let i = 0; i < steps; i++) {
    let x = Math.max(-limitX, Math.min(limitX, position.x + dx / steps))
    for (const box of obstacles) {
      x = clip(position.x, x, box.x, box.w, clearance(position.z - box.z, box.d))
    }
    let z = Math.max(-limitZ, Math.min(limitZ, position.z + dz / steps))
    for (const box of obstacles) {
      z = clip(position.z, z, box.z, box.d, clearance(x - box.x, box.w))
    }
    position.x = x
    position.z = z
  }
}
