import type { Vec2 } from './geometry';
import { DOCKS } from './layoutData';

/** Belt speed in m/s used both for the animation and for the local simulation's transit times. */
export const CONVEYOR_SPEED = 2;
/** Roller height of the kit conveyor modules. */
export const CONVEYOR_TOP = 0.665;

/** Receiving drop point → end of the inbound conveyor (inspection side). */
export const INBOUND_ROUTE: Vec2[] = [
  { x: -25, z: -25.5 },
  { x: -17, z: -25.5 },
];

/** Packing → outbound conveyor → sorter → chute of the given dock. */
export function outboundRoute(dockId: string): Vec2[] {
  const dock = DOCKS.items.find((d) => d.id === dockId) ?? DOCKS.items[DOCKS.items.length - 1];
  return [
    { x: 6.5, z: 10 },
    { x: 20, z: 10 },
    { x: 20, z: dock.z },
    { x: 24.1, z: dock.z },
  ];
}

export function routeLength(route: Vec2[]): number {
  let len = 0;
  for (let i = 1; i < route.length; i += 1) len += Math.hypot(route[i].x - route[i - 1].x, route[i].z - route[i - 1].z);
  return len;
}

export function pointOnRoute(route: Vec2[], distance: number): Vec2 {
  let remaining = distance;
  for (let i = 1; i < route.length; i += 1) {
    const a = route[i - 1];
    const b = route[i];
    const seg = Math.hypot(b.x - a.x, b.z - a.z);
    if (remaining <= seg) {
      const t = seg === 0 ? 0 : remaining / seg;
      return { x: a.x + (b.x - a.x) * t, z: a.z + (b.z - a.z) * t };
    }
    remaining -= seg;
  }
  return route[route.length - 1];
}

export interface ConveyorItem {
  id: string;
  kind: 'carton' | 'parcel';
  route: Vec2[];
  length: number;
  startedAt: number;
}

type Listener = (item: ConveyorItem) => void;
const listeners = new Set<Listener>();

/** Tiny event channel: the simulation announces items, the 3D conveyor renderer animates them. */
export const conveyorBus = {
  emit(item: ConveyorItem): void {
    listeners.forEach((l) => l(item));
  },
  subscribe(listener: Listener): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
};
