/**
 * Warehouse layout: every wall, prop, collider, NPC waypoint and interactable of the 3D world.
 *
 * The rack grid, zones, docks and spawn come from src/data/warehouse-layout.json.
 * Furniture/equipment placement is visual-only data that lives here. Renderers, physics colliders,
 * the navigation grid, the minimap and the interaction system all read this single structure, so the
 * picture, the collision and the NPC paths can never disagree.
 */
import type { ZoneId } from '../../domain/types';
import { boxRect, type Box, type Rect, type Vec2 } from './geometry';
import { BOUNDS, DOCKS, EMPLOYEE_DOOR, SPAWN, WAREHOUSE, ZONES } from './layoutData';
import { ALL_RACKS, PICK_SHELVES, STORAGE_RACKS, bayBox, bayCenterZ, locationCode, rackBox, type RackDef } from './racks';

export const WALL_THICKNESS = 0.3;
export const PARTITION_HEIGHT = 2.6;
/** Opening of the kit `wallDoor` module (employee door). */
export const DOOR_HEIGHT = 2.15;
/** Outside ground (yard, truck wheels) sits below the warehouse floor: the floor is a 1 m loading-dock plinth. */
export const YARD_Y = -1;

// ---------------------------------------------------------------- walls

export type WallKind = 'wall' | 'lintel' | 'barrier' | 'partition' | 'partitionLintel';

export interface WallPiece {
  id: string;
  kind: WallKind;
  box: Box;
}

interface Gap {
  from: number;
  to: number;
  height: number;
  blocked: boolean;
}

/** Builds a straight wall along x (axis 'x') or z (axis 'z') with door gaps. */
function buildWall(
  id: string,
  axis: 'x' | 'z',
  fixed: number,
  from: number,
  to: number,
  height: number,
  thickness: number,
  gaps: Gap[],
  partition = false,
): WallPiece[] {
  const pieces: WallPiece[] = [];
  const make = (a: number, b: number, y0: number, y1: number): Box =>
    axis === 'x'
      ? { x: (a + b) / 2, z: fixed, w: b - a, d: thickness, y: (y0 + y1) / 2, h: y1 - y0 }
      : { x: fixed, z: (a + b) / 2, w: thickness, d: b - a, y: (y0 + y1) / 2, h: y1 - y0 };
  const sorted = [...gaps].sort((g1, g2) => g1.from - g2.from);
  let cursor = from;
  sorted.forEach((gap, i) => {
    if (gap.from > cursor) pieces.push({ id: `${id}-s${i}`, kind: partition ? 'partition' : 'wall', box: make(cursor, gap.from, 0, height) });
    if (gap.height < height) {
      pieces.push({ id: `${id}-l${i}`, kind: partition ? 'partitionLintel' : 'lintel', box: make(gap.from, gap.to, gap.height, height) });
    }
    if (gap.blocked) pieces.push({ id: `${id}-b${i}`, kind: 'barrier', box: make(gap.from, gap.to, 0, gap.height) });
    cursor = gap.to;
  });
  if (cursor < to) pieces.push({ id: `${id}-end`, kind: partition ? 'partition' : 'wall', box: make(cursor, to, 0, height) });
  return pieces;
}

const H = WAREHOUSE.height;
const T = WALL_THICKNESS;
const doorHalf = DOCKS.doorWidth / 2;
const dockGaps = (side: 'west' | 'east'): Gap[] =>
  DOCKS.items
    .filter((d) => d.side === side)
    .map((d) => ({ from: d.z - doorHalf, to: d.z + doorHalf, height: DOCKS.doorHeight, blocked: true }));

/** Office glass partitions: along the main aisle, and towards the rest area. */
export const OFFICE_FRONT = { z: 17.5, from: BOUNDS.minX, to: -9, door: { from: -19, to: -16 } };
export const OFFICE_SIDE = { x: -9, from: 17.5, to: BOUNDS.maxZ, door: { from: 21, to: 24 } };

export const WALLS: WallPiece[] = [
  ...buildWall('wall-north', 'x', BOUNDS.minZ - T / 2, BOUNDS.minX - T, BOUNDS.maxX + T, H, T, []),
  ...buildWall('wall-south', 'x', BOUNDS.maxZ + T / 2, BOUNDS.minX - T, BOUNDS.maxX + T, H, T, [
    { from: EMPLOYEE_DOOR.x - EMPLOYEE_DOOR.width / 2, to: EMPLOYEE_DOOR.x + EMPLOYEE_DOOR.width / 2, height: DOOR_HEIGHT, blocked: true },
  ]),
  ...buildWall('wall-west', 'z', BOUNDS.minX - T / 2, BOUNDS.minZ, BOUNDS.maxZ, H, T, dockGaps('west')),
  ...buildWall('wall-east', 'z', BOUNDS.maxX + T / 2, BOUNDS.minZ, BOUNDS.maxZ, H, T, dockGaps('east')),
  ...buildWall('office-front', 'x', OFFICE_FRONT.z, OFFICE_FRONT.from, OFFICE_FRONT.to, PARTITION_HEIGHT, 0.16, [{ ...OFFICE_FRONT.door, height: DOOR_HEIGHT, blocked: false }], true),
  ...buildWall('office-side', 'z', OFFICE_SIDE.x, OFFICE_SIDE.from, OFFICE_SIDE.to, PARTITION_HEIGHT, 0.16, [{ ...OFFICE_SIDE.door, height: DOOR_HEIGHT, blocked: false }], true),
];

// ---------------------------------------------------------------- props

export type PropKind =
  | 'pallet'
  | 'palletStack'
  | 'truck'
  | 'conveyor'
  | 'workTable'
  | 'packingTable'
  | 'toteRack'
  | 'boxShelf'
  | 'pickCart'
  | 'forklift'
  | 'palletJack'
  | 'desk'
  | 'managerDesk'
  | 'meetingTable'
  | 'chair'
  | 'restTable'
  | 'vending'
  | 'waterCooler'
  | 'sofa'
  | 'coffeeTable'
  | 'locker'
  | 'timeClock'
  | 'gearRack'
  | 'bench'
  | 'plant'
  | 'printer'
  | 'monitorWall'
  | 'noticeBoard'
  | 'containerOffice'
  /** Any other model of the low-poly kit, named by `asset` (decor and equipment). */
  | 'kit';

export interface Prop {
  id: string;
  kind: PropKind;
  /** Footprint center. */
  x: number;
  z: number;
  /** World-aligned footprint size and height. */
  w: number;
  d: number;
  h: number;
  /** Facing yaw of the model front (0 = +z). */
  rot: number;
  /** Base elevation (wall-mounted props, the yard outside at YARD_Y). */
  y?: number;
  zone: ZoneId;
  collide?: boolean;
  /** Flow direction for conveyors, etc. */
  dir?: Vec2;
  variant?: string;
  loaded?: boolean;
  /** Kit model id for `kind: 'kit'` (see game/kit/manifest.ts). */
  asset?: string;
}

const props: Prop[] = [];
const add = (p: Omit<Prop, 'rot'> & { rot?: number }) => props.push({ rot: 0, ...p });
/** Kit model placed by its footprint (size given world-aligned, after rotation). */
const kit = (id: string, asset: string, zone: ZoneId, x: number, z: number, w: number, d: number, h: number, extra: Partial<Prop> = {}) =>
  add({ id, kind: 'kit', asset, zone, x, z, w, d, h, ...extra });
const FACE_N = Math.PI; // facing -z
const FACE_S = 0; // facing +z
const FACE_E = Math.PI / 2; // facing +x
const FACE_W = -Math.PI / 2; // facing -x

const IN_DOCKS = DOCKS.items.filter((d) => d.side === 'west');
const OUT_DOCKS = DOCKS.items.filter((d) => d.side === 'east');

// --- Trucks backed up to every dock (outside, on the yard).
const TRUCK_LENGTH = 7.69;
for (const dock of DOCKS.items) {
  const sign = dock.side === 'west' ? -1 : 1;
  add({
    id: `truck-${dock.id}`,
    kind: 'truck',
    zone: dock.zone,
    x: sign * (BOUNDS.maxX + 0.3 + TRUCK_LENGTH / 2),
    z: dock.z,
    y: YARD_Y,
    w: TRUCK_LENGTH,
    d: 2.44,
    h: 3.52,
    rot: sign < 0 ? FACE_W : FACE_E,
    collide: false,
    variant: dock.side === 'west' ? 'inbound' : 'outbound',
  });
}

// --- Receiving (A)
for (const dock of IN_DOCKS) {
  add({ id: `inbound-pallet-${dock.id}-a`, kind: 'pallet', zone: 'RECEIVING', x: -26.6, z: dock.z - 1.9, w: 1.1, d: 1.5, h: 1.2, loaded: true, variant: dock.id });
  add({ id: `inbound-pallet-${dock.id}-b`, kind: 'pallet', zone: 'RECEIVING', x: -26.6, z: dock.z + 1.9, w: 1.1, d: 1.5, h: 1.2, loaded: true, variant: `${dock.id}-b` });
}
add({ id: 'recv-table-1', kind: 'workTable', zone: 'RECEIVING', x: -22, z: -15, w: 1.0, d: 2.2, h: 0.9, rot: FACE_W });
add({ id: 'recv-table-2', kind: 'workTable', zone: 'RECEIVING', x: -22, z: -5, w: 1.0, d: 2.2, h: 0.9, rot: FACE_W });
add({ id: 'conveyor-inbound', kind: 'conveyor', zone: 'RECEIVING', x: -21, z: -25.5, w: 9, d: 1.0, h: 0.99, dir: { x: 1, z: 0 } });
add({ id: 'pallet-jack-1', kind: 'palletJack', zone: 'RECEIVING', x: -23, z: 9.5, w: 0.6, d: 1.8, h: 1.3, rot: FACE_N });
add({ id: 'pallet-stack-1', kind: 'palletStack', zone: 'RECEIVING', x: -24.6, z: 11.6, w: 1.5, d: 1.1, h: 0.85 });
add({ id: 'pallet-stack-2', kind: 'palletStack', zone: 'RECEIVING', x: -22.4, z: 11.6, w: 1.5, d: 1.1, h: 0.5 });
// Two-storey site office (kit containers) with its stair against the west wall.
add({ id: 'site-office', kind: 'containerOffice', zone: 'RECEIVING', x: -28.6, z: 9.3, w: 2.52, d: 6.18, h: 5.26 });
kit('site-office-stairs', 'stairsMetal', 'RECEIVING', -28.6, 4.7, 2.28, 2.91, 3.63, { rot: FACE_N });
kit('decor-barrels-pile', 'barrelsPile', 'RECEIVING', -28.4, -26.3, 2.46, 1.08, 1.14);

// --- Inspection (B)
[-18, -10, -2].forEach((z, i) =>
  add({ id: `insp-table-${i + 1}`, kind: 'workTable', zone: 'INSPECTION', x: -17.5, z, w: 1.2, d: 2.4, h: 0.9, rot: FACE_W, variant: 'inspection' }),
);
add({ id: 'insp-wait-1', kind: 'pallet', zone: 'INSPECTION', x: -15.2, z: -24.2, w: 1.1, d: 1.5, h: 1.1, loaded: true, variant: 'insp-1' });
add({ id: 'insp-wait-2', kind: 'pallet', zone: 'INSPECTION', x: -19.6, z: 9, w: 1.1, d: 1.5, h: 1.1, loaded: true, variant: 'insp-2' });
/** Putaway staging pallets: their load reflects the WMS putaway queue. */
export const PUTAWAY_STAGE_PALLETS = [3, 5, 7].map((z, i) => ({ id: `putaway-stage-${i + 1}`, x: -16.2, z }));
PUTAWAY_STAGE_PALLETS.forEach((p) => add({ id: p.id, kind: 'pallet', zone: 'INSPECTION', x: p.x, z: p.z, w: 1.1, d: 1.5, h: 0.2, variant: 'stage' }));

// --- Storage (C)
add({ id: 'forklift-1', kind: 'forklift', zone: 'STORAGE', x: -7.5, z: 5, w: 1.4, d: 3.6, h: 2.3, rot: FACE_N });
add({ id: 'pallet-stack-3', kind: 'palletStack', zone: 'STORAGE', x: -11, z: 10.8, w: 1.5, d: 1.1, h: 0.7 });
// Cantilever racks with long goods along the north wall (kit decor).
(
  [
    ['rackPipes', -11.5, 2.92],
    ['rackBoards', -7.5, 2.89],
    ['rackTires', -3.5, 2.5],
    ['rackWires', 0.5, 2.6],
  ] as const
).forEach(([asset, x, w]) => kit(`decor-${asset}`, asset, 'STORAGE', x, -26.6, w, 1.6, 3.1));
kit('decor-lift-high', 'lift3', 'STORAGE', -2, 3.2, 1.07, 1.96, 4.03);
kit('decor-lift-low', 'lift1', 'STORAGE', 0.2, 3.2, 1.07, 1.96, 2.03);
kit('decor-tarp-load', 'tarpLoad', 'STORAGE', -2, 10.6, 1.77, 1.39, 0.92);
kit('decor-drum-load', 'barrelsBlue', 'STORAGE', 0.4, 10.6, 1.56, 1.11, 0.89);
kit('decor-tire-load', 'tireLoad', 'STORAGE', 2.8, 10.6, 1.5, 1.1, 0.7);
kit('decor-step-ladder', 'stepLadder', 'STORAGE', -12.6, -24.2, 0.62, 1.07, 1.74);
// Structural columns along the main aisle.
[-22.5, -7.5, 7.5, 22.5].forEach((x, i) => kit(`column-${i + 1}`, 'columnGuard', 'STORAGE', x, 12.9, 0.84, 0.84, 7.44));

// --- Picking (D)
export const PICK_CARTS = [10.6, 12.2, 13.8].map((x, i) => ({ id: `pick-cart-${i + 1}`, x, z: -9.6 }));
PICK_CARTS.forEach((c) => add({ id: c.id, kind: 'pickCart', zone: 'PICKING', x: c.x, z: c.z, w: 0.6, d: 1.0, h: 1.0, rot: FACE_N }));

// --- Packing (E)
export const PACK_STATIONS = [
  { id: 'PACK-01', x: 8, z: -3 },
  { id: 'PACK-02', x: 14, z: -3 },
  { id: 'PACK-03', x: 8, z: 4 },
  { id: 'PACK-04', x: 14, z: 4 },
];
PACK_STATIONS.forEach((s) => add({ id: `pack-${s.id}`, kind: 'packingTable', zone: 'PACKING', x: s.x, z: s.z, w: 2.4, d: 1.0, h: 0.9, rot: FACE_S }));
add({ id: 'tote-rack-packin', kind: 'toteRack', zone: 'PACKING', x: 5.2, z: -1, w: 0.6, d: 1.8, h: 1.4, rot: FACE_E });
add({ id: 'box-shelf-1', kind: 'boxShelf', zone: 'PACKING', x: 16.4, z: -1, w: 0.6, d: 2.0, h: 1.6, rot: FACE_W });
add({ id: 'conveyor-outbound', kind: 'conveyor', zone: 'PACKING', x: 12.75, z: 10, w: 13.5, d: 1.0, h: 0.99, dir: { x: 1, z: 0 } });
kit('decor-tote-stack', 'bins', 'PACKING', 5.4, 7.5, 1.5, 1.1, 1.19);

// --- Shipping (F)
add({ id: 'conveyor-sorter', kind: 'conveyor', zone: 'SHIPPING', x: 20, z: -5.25, w: 1.0, d: 31.5, h: 0.99, dir: { x: 0, z: -1 } });
for (const dock of OUT_DOCKS) {
  add({ id: `chute-${dock.id}`, kind: 'conveyor', zone: 'SHIPPING', x: 22.5, z: dock.z, w: 4, d: 0.9, h: 0.99, dir: { x: 1, z: 0 }, variant: 'chute' });
  add({ id: `outbound-pallet-${dock.id}-a`, kind: 'pallet', zone: 'SHIPPING', x: 26.8, z: dock.z - 2.0, w: 1.1, d: 1.5, h: 0.2, variant: 'outbound' });
  add({ id: `outbound-pallet-${dock.id}-b`, kind: 'pallet', zone: 'SHIPPING', x: 26.8, z: dock.z + 2.0, w: 1.1, d: 1.5, h: 0.2, variant: 'outbound' });
}
add({ id: 'shipping-desk', kind: 'workTable', zone: 'SHIPPING', x: 25, z: 9, w: 2.0, d: 0.9, h: 0.9, rot: FACE_S, variant: 'shipping' });
kit('decor-cable-drum-l', 'drumL', 'SHIPPING', 28.5, -25.9, 1.2, 1.14, 1.16, { rot: FACE_E });
kit('decor-cable-drum-s', 'drumS', 'SHIPPING', 26.9, -26.2, 1.2, 1.14, 0.81, { rot: FACE_E });
kit('decor-generator', 'generator', 'SHIPPING', 28.9, 5.2, 0.65, 0.98, 0.72, { rot: FACE_W });
kit('decor-floodlight', 'floodlight', 'SHIPPING', 28.9, 11.6, 0.72, 0.86, 1.95, { rot: FACE_W });

// --- Yard outside the docks (y = YARD_Y; seen through the open gates).
kit('yard-container-in', 'container', 'RECEIVING', -40, -26, 6.18, 2.52, 2.63, { rot: FACE_E, y: YARD_Y, collide: false });
kit('yard-container-out', 'container', 'SHIPPING', 40, -26, 6.18, 2.52, 2.63, { rot: FACE_E, y: YARD_Y, collide: false });
kit('yard-van', 'van', 'SHIPPING', 37, 8, 2.24, 5.41, 2.15, { rot: FACE_N, y: YARD_Y, collide: false });
kit('yard-delivery', 'delivery', 'RECEIVING', -37, 8, 2.5, 5.72, 2.83, { rot: FACE_S, y: YARD_Y, collide: false });
[-25, -15, -5, 5].forEach((z, i) => {
  kit(`yard-guard-w-${i}`, 'guardPost', 'RECEIVING', BOUNDS.minX - 0.6, z, 0.3, 0.51, 1.53, { y: YARD_Y, collide: false });
  kit(`yard-guard-e-${i}`, 'guardPost', 'SHIPPING', BOUNDS.maxX + 0.6, z, 0.3, 0.51, 1.53, { y: YARD_Y, collide: false });
});

// Yard traffic gear (kit): barrier gates, stop signs, speed bumps, jersey barriers, a waiting driver.
kit('yard-gate-e', 'slagbaum', 'SHIPPING', 40, 17, 4.71, 0.63, 1.23, { y: YARD_Y, collide: false });
kit('yard-gate-w', 'slagbaum', 'RECEIVING', -40, 17, 4.71, 0.63, 1.23, { rot: Math.PI, y: YARD_Y, collide: false });
kit('yard-stop-e', 'stopSign', 'SHIPPING', 43.2, 18, 0.62, 0.32, 2.46, { rot: FACE_W, y: YARD_Y, collide: false });
kit('yard-stop-w', 'stopSign', 'RECEIVING', -43.2, 18, 0.62, 0.32, 2.46, { rot: FACE_E, y: YARD_Y, collide: false });
kit('yard-bump-e', 'speedBump', 'SHIPPING', 36, 13, 3, 0.44, 0.08, { y: YARD_Y, collide: false });
kit('yard-bump-w', 'speedBump', 'RECEIVING', -36, 13, 3, 0.44, 0.08, { y: YARD_Y, collide: false });
[-1, 1].forEach((side) =>
  [0, 1, 2].forEach((i) =>
    kit(`yard-jersey-${side}-${i}`, 'jersey', side < 0 ? 'RECEIVING' : 'SHIPPING', side * 44, -16 + i * 2.1, 0.6, 2, 0.91, { rot: FACE_E, y: YARD_Y, collide: false }),
  ),
);
kit('yard-driver', 'driver', 'SHIPPING', 35.4, 11.8, 0.84, 0.6, 1.7, { rot: FACE_W, y: YARD_Y, collide: false });
kit('decor-strap-coil', 'strapS', 'SHIPPING', 27.4, 10.9, 0.97, 0.78, 0.36);
// Section posts beside the main-aisle columns (kit section signs).
[-22.5, 7.5].forEach((x, i) => kit(`section-sign-${i + 1}`, 'sectionSign', 'STORAGE', x + 0.65, 12.9, 0.38, 0.06, 1.65));

// --- Office (G)
[-27, -23.5, -20].forEach((x, i) =>
  [20.3, 24.3].forEach((z, j) => {
    add({ id: `desk-${i}-${j}`, kind: 'desk', zone: 'OFFICE', x, z, w: 1.8, d: 0.9, h: 0.75, rot: FACE_S });
    add({ id: `desk-chair-${i}-${j}`, kind: 'chair', zone: 'OFFICE', x, z: z + 0.95, w: 0.55, d: 0.55, h: 0.9, rot: FACE_N, variant: 'office' });
  }),
);
add({ id: 'manager-desk', kind: 'managerDesk', zone: 'OFFICE', x: -12, z: 24.8, w: 2.4, d: 1.1, h: 0.78, rot: FACE_S });
add({ id: 'manager-chair', kind: 'chair', zone: 'OFFICE', x: -12, z: 26.1, w: 0.6, d: 0.6, h: 1.0, rot: FACE_N, variant: 'office' });
add({ id: 'meeting-table', kind: 'meetingTable', zone: 'OFFICE', x: -13.5, z: 21, w: 3.0, d: 1.4, h: 0.75 });
[
  [-14.5, 19.8, FACE_S],
  [-12.5, 19.8, FACE_S],
  [-14.5, 22.2, FACE_N],
  [-12.5, 22.2, FACE_N],
].forEach(([x, z, rot], i) => add({ id: `meeting-chair-${i}`, kind: 'chair', zone: 'OFFICE', x, z, w: 0.5, d: 0.5, h: 0.85, rot, collide: false }));
add({ id: 'monitor-wall', kind: 'monitorWall', zone: 'OFFICE', x: -17, z: 27.32, w: 6, d: 0.3, h: 2.6, y: 1.2, collide: false, rot: FACE_N });
add({ id: 'office-printer', kind: 'printer', zone: 'OFFICE', x: -29.3, z: 22.4, w: 0.6, d: 0.8, h: 1.0, rot: FACE_E });
add({ id: 'plant-o1', kind: 'plant', zone: 'OFFICE', x: -29.2, z: 18.4, w: 0.6, d: 0.6, h: 1.4 });
add({ id: 'plant-o2', kind: 'plant', zone: 'OFFICE', x: -9.8, z: 26.7, w: 0.6, d: 0.6, h: 1.4 });

// --- Rest area (H)
export const REST_TABLES = [
  { x: -5.5, z: 21 },
  { x: 0, z: 21 },
  { x: -5.5, z: 25 },
  { x: 0, z: 25 },
];
export interface RestSeat {
  id: string;
  seat: Vec2;
  approach: Vec2;
  face: Vec2;
}
export const REST_SEATS: RestSeat[] = [];
REST_TABLES.forEach((t, i) => {
  add({ id: `rest-table-${i}`, kind: 'restTable', zone: 'REST', x: t.x, z: t.z, w: 1.4, d: 1.4, h: 0.75 });
  const offsets: [number, number][] = [
    [0, -1.05],
    [0, 1.05],
    [-1.05, 0],
    [1.05, 0],
  ];
  offsets.forEach(([ox, oz], j) => {
    const seat = { x: t.x + ox, z: t.z + oz };
    const len = Math.hypot(ox, oz);
    add({ id: `rest-chair-${i}-${j}`, kind: 'chair', zone: 'REST', x: seat.x, z: seat.z, w: 0.5, d: 0.5, h: 0.85, rot: Math.atan2(-ox, -oz), collide: false });
    REST_SEATS.push({ id: `seat-${i}-${j}`, seat, approach: { x: t.x + (ox / len) * 1.85, z: t.z + (oz / len) * 1.85 }, face: { x: t.x, z: t.z } });
  });
});
add({ id: 'vending-1', kind: 'vending', zone: 'REST', x: 2.8, z: 26.95, w: 1.4, d: 0.9, h: 1.9, rot: FACE_N, variant: 'drink' });
add({ id: 'vending-2', kind: 'vending', zone: 'REST', x: 4.5, z: 26.95, w: 1.4, d: 0.9, h: 1.9, rot: FACE_N, variant: 'snack' });
add({ id: 'water-cooler', kind: 'waterCooler', zone: 'REST', x: 6.3, z: 27.15, w: 0.45, d: 0.45, h: 1.2, rot: FACE_N });
add({ id: 'sofa', kind: 'sofa', zone: 'REST', x: 8.2, z: 22, w: 0.9, d: 2.4, h: 0.85, rot: FACE_W });
add({ id: 'coffee-table', kind: 'coffeeTable', zone: 'REST', x: 6.7, z: 22, w: 0.6, d: 1.2, h: 0.4 });
add({ id: 'plant-r1', kind: 'plant', zone: 'REST', x: -8.2, z: 26.8, w: 0.6, d: 0.6, h: 1.4 });
add({ id: 'plant-r2', kind: 'plant', zone: 'REST', x: 8.2, z: 18.3, w: 0.6, d: 0.6, h: 1.4 });

// --- Lobby (L)
[19.6, 23.4].forEach((z, i) => add({ id: `locker-${i}`, kind: 'locker', zone: 'LOBBY', x: 9.6, z, w: 0.6, d: 3.6, h: 1.9, rot: FACE_E }));
add({ id: 'time-clock', kind: 'timeClock', zone: 'LOBBY', x: 19.5, z: 27.2, w: 0.6, d: 0.3, h: 1.6, rot: FACE_N });
add({ id: 'gear-rack', kind: 'gearRack', zone: 'LOBBY', x: 26.5, z: 27.2, w: 2.0, d: 0.5, h: 1.8, rot: FACE_N });
add({ id: 'bench', kind: 'bench', zone: 'LOBBY', x: 14, z: 27.2, w: 2.0, d: 0.5, h: 0.45, rot: FACE_N });
add({ id: 'notice-board', kind: 'noticeBoard', zone: 'LOBBY', x: 11.4, z: 27.42, w: 2.4, d: 0.1, h: 1.2, y: 1.2, collide: false, rot: FACE_N });
add({ id: 'plant-l1', kind: 'plant', zone: 'LOBBY', x: 29.3, z: 26.8, w: 0.6, d: 0.6, h: 1.4 });

export const PROPS: Prop[] = props;

export function propBox(p: Prop): Box {
  const y0 = p.y ?? 0;
  return { x: p.x, z: p.z, w: p.w, d: p.d, y: y0 + p.h / 2, h: p.h };
}

// ---------------------------------------------------------------- obstacles (physics + navigation)

export type ObstacleKind = WallKind | 'rack' | 'prop';

export interface Obstacle {
  id: string;
  kind: ObstacleKind;
  box: Box;
}

export const OBSTACLES: Obstacle[] = [
  ...WALLS.filter((w) => w.box.y - w.box.h / 2 < 2).map((w) => ({ id: w.id, kind: w.kind, box: w.box })),
  ...ALL_RACKS.map((r) => ({ id: `rack-${r.id}`, kind: 'rack' as const, box: rackBox(r) })),
  ...PROPS.filter((p) => p.collide !== false && (p.y ?? 0) < 1.5).map((p) => ({ id: p.id, kind: 'prop' as const, box: propBox(p) })),
];

/** Lintels sit above head height; they only matter for the camera, so they get colliders but no nav blocking. */
export const OVERHEAD_COLLIDERS: Obstacle[] = WALLS.filter((w) => w.box.y - w.box.h / 2 >= 2).map((w) => ({ id: w.id, kind: w.kind, box: w.box }));

// ---------------------------------------------------------------- named spots for NPC work

export interface Spot extends Vec2 {
  /** Point the worker looks at while working. */
  face?: Vec2;
}

const spot = (x: number, z: number, face?: Vec2): Spot => ({ x, z, face });

export const SPOTS = {
  receivingHome: spot(-24, 6),
  inboundConveyorDrop: spot(-25, -24.2, { x: -25, z: -25.5 }),
  receivingTables: [spot(-23.5, -15, { x: -22, z: -15 }), spot(-23.5, -5, { x: -22, z: -5 })],
  inboundPallet: Object.fromEntries(IN_DOCKS.map((d) => [d.id, spot(-26.6, d.z, { x: -26.6, z: d.z - 1.9 })])) as Record<string, Spot>,
  inspectionTables: [-18, -10, -2].map((z) => spot(-19.4, z, { x: -17.5, z })),
  putawayStagePickup: spot(-17.8, 5, { x: -16.2, z: 5 }),
  putawayHome: spot(-9.5, 1.8),
  forkliftHome: spot(-5.6, 7.6),
  pickingHome: spot(8.5, -9.6),
  pickCartPickup: spot(PICK_CARTS[1].x, -8.3, { x: PICK_CARTS[1].x, z: PICK_CARTS[1].z }),
  /** One pickup spot per cart, so a crowd of pickers spreads over the carts. */
  pickCartPickups: PICK_CARTS.map((c) => spot(c.x, -8.3, { x: c.x, z: c.z })),
  packIn: spot(6.6, -1, { x: 5.2, z: -1 }),
  packStations: Object.fromEntries(PACK_STATIONS.map((s) => [s.id, spot(s.x, s.z + 1.3, { x: s.x, z: s.z })])) as Record<string, Spot>,
  shippingHome: spot(23, 6),
  chuteEnd: Object.fromEntries(OUT_DOCKS.map((d) => [d.id, spot(25.1, d.z, { x: 24.3, z: d.z })])) as Record<string, Spot>,
  outboundPallet: Object.fromEntries(OUT_DOCKS.map((d) => [d.id, spot(25.6, d.z - 2.0, { x: 26.8, z: d.z - 2.0 })])) as Record<string, Spot>,
  truckDoor: Object.fromEntries(OUT_DOCKS.map((d) => [d.id, spot(28.6, d.z, { x: 31, z: d.z })])) as Record<string, Spot>,
  managerHome: spot(-14.8, 25.2),
  officeMonitor: spot(-17, 25.4, { x: -17, z: 27.3 }),
  patrol: [spot(-23, 15), spot(-10, 15), spot(0, 15), spot(10, -6.5), spot(23, 5), spot(18, 15), spot(-18.5, 9)],
};

// ---------------------------------------------------------------- interactables

export type InteractableKind =
  | 'RACK_BAY'
  | 'PICK_BAY'
  | 'WORK_TABLE'
  | 'INBOUND_DOCK'
  | 'PACKING_STATION'
  | 'SHIPPING_DOCK'
  | 'OFFICE_MONITOR'
  | 'TIME_CLOCK'
  | 'VENDING'
  | 'FORKLIFT'
  | 'INBOUND_CONVEYOR'
  | 'PUTAWAY_STAGE'
  | 'PICK_CART'
  | 'PACK_IN'
  | 'OUTBOUND_DOCK'
  | 'NPC';

/**
 * PRD §11: a 3D object carries the identifiers of the business entity it visualizes.
 * Selecting the object looks the entity up; the object itself never owns business state.
 */
export interface WarehouseObjectRef {
  objectId: string;
  objectType: string;
  entityType: string;
  entityId: string;
}

export interface InteractableDef {
  id: string;
  kind: InteractableKind;
  label: string;
  rect: Rect;
  /** Where the floating prompt appears. */
  anchor: { x: number; y: number; z: number };
  range: number;
  ref: WarehouseObjectRef;
  /** Location codes covered by a rack bay, bottom level first. */
  locations?: string[];
}

const DEFAULT_RANGE = 2.5;

function bayInteractables(racks: RackDef[], kind: 'RACK_BAY' | 'PICK_BAY'): InteractableDef[] {
  const out: InteractableDef[] = [];
  for (const rack of racks) {
    for (let bay = 1; bay <= rack.bays; bay += 1) {
      const box = bayBox(rack, bay);
      const bayLabel = String(bay).padStart(2, '0');
      out.push({
        id: `bay-${rack.id}-${bayLabel}`,
        kind,
        label: `${rack.id} 랙 ${bayLabel}번 칸 로케이션 조회`,
        rect: boxRect(box),
        anchor: { x: rack.x, y: kind === 'RACK_BAY' ? 2.4 : 2.0, z: bayCenterZ(rack, bay) },
        range: DEFAULT_RANGE,
        ref: { objectId: `rack-${rack.id}-xx-${bayLabel}`, objectType: 'RACK_BAY', entityType: 'LOCATION', entityId: `${rack.id}-*-${bayLabel}` },
        locations: Array.from({ length: rack.levels }, (_, i) => locationCode(rack.id, i + 1, bay)),
      });
    }
  }
  return out;
}

function propInteractable(propId: string, kind: InteractableKind, label: string, entityType: string, entityId: string, range = DEFAULT_RANGE): InteractableDef {
  const p = PROPS.find((pr) => pr.id === propId);
  if (!p) throw new Error(`prop ${propId} missing`);
  const box = propBox(p);
  return {
    id: `int-${propId}`,
    kind,
    label,
    rect: boxRect(box),
    anchor: { x: p.x, y: (p.y ?? 0) + p.h + 0.6, z: p.z },
    range,
    ref: { objectId: propId, objectType: p.kind.toUpperCase(), entityType, entityId },
  };
}

/** Interaction area that is not a single prop (a group of pallets, a conveyor section, a dock door). */
function areaInteractable(id: string, kind: InteractableKind, label: string, rect: Rect, anchorY: number, entityType: string, entityId: string, range = DEFAULT_RANGE): InteractableDef {
  return {
    id,
    kind,
    label,
    rect,
    anchor: { x: (rect.minX + rect.maxX) / 2, y: anchorY, z: (rect.minZ + rect.maxZ) / 2 },
    range,
    ref: { objectId: id, objectType: kind, entityType, entityId },
  };
}

const stageRect = (): Rect => {
  const xs = PUTAWAY_STAGE_PALLETS.map((p) => p.x);
  const zs = PUTAWAY_STAGE_PALLETS.map((p) => p.z);
  return { minX: Math.min(...xs) - 0.5, maxX: Math.max(...xs) + 0.5, minZ: Math.min(...zs) - 0.6, maxZ: Math.max(...zs) + 0.6 };
};

export const INTERACTABLES: InteractableDef[] = [
  ...bayInteractables(STORAGE_RACKS, 'RACK_BAY'),
  ...bayInteractables(PICK_SHELVES, 'PICK_BAY'),
  ...IN_DOCKS.map((d) => propInteractable(`inbound-pallet-${d.id}-a`, 'INBOUND_DOCK', `입고 도크 ${d.id} · 입고 예정(ASN) 확인`, 'DOCK', d.id)),
  ...DOCKS.items
    .filter((d) => d.side === 'east')
    .map((d) => propInteractable(`chute-${d.id}`, 'SHIPPING_DOCK', `${d.id} 분류 라인 끝 · 상태 확인`, 'DOCK', d.id)),
  ...DOCKS.items
    .filter((d) => d.side === 'east')
    .map((d) => areaInteractable(`int-outbound-${d.id}`, 'OUTBOUND_DOCK', `출고 도크 ${d.id} 상차 · 출고 현황`, { minX: 27.8, maxX: 29.8, minZ: d.z - 1.6, maxZ: d.z + 1.6 }, 2.4, 'DOCK', d.id)),
  areaInteractable('int-conveyor-inbound', 'INBOUND_CONVEYOR', '입고 컨베이어 투입구', { minX: -25.7, maxX: -24.3, minZ: -26, maxZ: -25 }, 1.6, 'CONVEYOR', 'CONV-IN'),
  areaInteractable('int-putaway-stage', 'PUTAWAY_STAGE', '적치 대기 팔레트', stageRect(), 1.3, 'STAGING', 'STAGE-PUTAWAY'),
  // One per cart (a single wide area would outrank a person standing next to the carts).
  ...PICK_CARTS.map((c) => areaInteractable(`int-${c.id}`, 'PICK_CART', '피킹 카트 보관소', { minX: c.x - 0.4, maxX: c.x + 0.4, minZ: c.z - 0.6, maxZ: c.z + 0.6 }, 1.7, 'EQUIPMENT', 'CART-PARK')),
  propInteractable('tote-rack-packin', 'PACK_IN', 'PACK-IN 토트 랙', 'STAGING', 'PACK-IN'),
  propInteractable('recv-table-1', 'WORK_TABLE', '입고 검수대 확인', 'WORK_STATION', 'RECV-01'),
  propInteractable('recv-table-2', 'WORK_TABLE', '입고 검수대 확인', 'WORK_STATION', 'RECV-02'),
  propInteractable('insp-table-1', 'WORK_TABLE', '검수 작업대 확인', 'WORK_STATION', 'INSP-01'),
  propInteractable('insp-table-2', 'WORK_TABLE', '검수 작업대 확인', 'WORK_STATION', 'INSP-02'),
  propInteractable('insp-table-3', 'WORK_TABLE', '검수 작업대 확인', 'WORK_STATION', 'INSP-03'),
  ...PACK_STATIONS.map((s) => propInteractable(`pack-${s.id}`, 'PACKING_STATION', `포장 작업대 ${s.id} 확인`, 'WORK_STATION', s.id)),
  propInteractable('monitor-wall', 'OFFICE_MONITOR', '작업 현황 모니터 보기', 'DASHBOARD', 'OPS', 3.5),
  propInteractable('time-clock', 'TIME_CLOCK', '출근 체크', 'ATTENDANCE', 'CLOCK-01'),
  propInteractable('vending-1', 'VENDING', '음료 뽑기', 'FACILITY', 'VENDING-1'),
  propInteractable('forklift-1', 'FORKLIFT', '지게차 살펴보기', 'EQUIPMENT', 'FORKLIFT-1'),
];

// ---------------------------------------------------------------- zones

export function zoneAt(p: Vec2): ZoneId | null {
  for (const z of ZONES) {
    if (p.x >= z.rect.minX && p.x < z.rect.maxX && p.z >= z.rect.minZ && p.z < z.rect.maxZ) return z.id;
  }
  return null;
}

export const PLAYER_SPAWN = { x: SPAWN.x, z: SPAWN.z, rotationY: SPAWN.rotationY };
