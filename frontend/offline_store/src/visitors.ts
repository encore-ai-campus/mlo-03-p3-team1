import { displays, viewingSpot } from './layout'
import { path, type Point } from './navigation/path'

export type Visitor = Point & { yaw: number; speed: number }
type Walk = Visitor & { stop: number; wait: number; pace: number; route: Point[] }

const stops = displays.map(viewingSpot)

export class Visitors {
  readonly people: Walk[]

  constructor(count: number, private readonly random = Math.random) {
    this.people = Array.from({ length: count }, (_, index) => {
      const stop = index % stops.length
      const current = stops[stop]
      const visitor: Walk = {
        x: current.x, z: current.z, yaw: current.yaw + Math.PI,
        speed: 0, pace: 0.95 + this.random() * 0.5,
        stop, route: [], wait: 1 + index % 4,
      }
      if (index >= stops.length) {
        this.walkTo(visitor, (stop + 3) % stops.length)
        const next = visitor.route[0]
        visitor.x += (next.x - visitor.x) * 0.45
        visitor.z += (next.z - visitor.z) * 0.45
        visitor.wait = 0
      }
      return visitor
    })
  }

  private walkTo(visitor: Walk, stop: number) {
    visitor.route = path(visitor, stops[stop])
    visitor.stop = stop
  }

  tick(dt: number) {
    if (dt <= 0) return
    for (const visitor of this.people) {
      visitor.speed = 0
      if (!visitor.route.length) {
        visitor.wait -= dt
        if (visitor.wait <= 0) {
          const next = 1 + Math.floor(this.random() * (stops.length - 1))
          this.walkTo(visitor, (visitor.stop + next) % stops.length)
          visitor.wait = 2 + this.random() * 3
        }
        continue
      }
      const next = visitor.route[0]
      const dx = next.x - visitor.x
      const dz = next.z - visitor.z
      const remaining = Math.hypot(dx, dz)
      const step = visitor.pace * dt
      if (remaining <= step) {
        visitor.x = next.x
        visitor.z = next.z
        visitor.route.shift()
      } else {
        visitor.x += dx * step / remaining
        visitor.z += dz * step / remaining
        visitor.speed = visitor.pace
        const turn = Math.atan2(dx, dz) - visitor.yaw
        visitor.yaw += Math.atan2(Math.sin(turn), Math.cos(turn)) * Math.min(1, 10 * dt)
      }
    }
  }
}
