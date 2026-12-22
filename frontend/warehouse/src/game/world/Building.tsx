import { useMemo } from 'react';
import { StaticMerge } from '../core/StaticMerge';
import { KitBuilder } from '../kit/builder';
import { blockId, partitionId } from '../kit/custom';
import { registerKitModel } from '../kit/kitAssets';
import { Kit } from '../kit/KitModel';
import { C } from '../kit/palette';
import { PROPS, PUTAWAY_STAGE_PALLETS, WALLS, YARD_Y } from './layout';
import { BOUNDS, DOCKS, EMPLOYEE_DOOR, MAIN_AISLE, ZONES } from './layoutData';
import { ALL_RACKS, RACK_GUARD } from './racks';
import { zoneSignSpots } from './Signs';

/**
 * The hall, assembled from the low-poly kit's 5 m building modules (참고/glb/building): floor tiles,
 * corrugated walls with a window band, dock gates, the employee door, roof modules, pendant lamps and
 * ducts. Floor paint, office floors, glass partitions and the yard are kit-style models built here.
 */

const MODULE = 5;
const WALL_H = 5;
/** Kit walls stand 0.1 m inside their module line: shifting them out puts the inner face on the bounds. */
const WALL_OFFSET = 0.1;
const PI = Math.PI;

const centers = (min: number, max: number) => Array.from({ length: Math.round((max - min) / MODULE) }, (_, i) => min + MODULE / 2 + i * MODULE);
const X_CENTERS = centers(BOUNDS.minX, BOUNDS.maxX);
const Z_CENTERS = centers(BOUNDS.minZ, BOUNDS.maxZ);

interface Placed {
  id: string;
  x: number;
  y?: number;
  z: number;
  ry?: number;
}

// ------------------------------------------------------------------ floor

const dockAt = (side: 'west' | 'east', z: number) => DOCKS.items.some((d) => d.side === side && Math.abs(d.z - z) < 0.01);
/** The 5 m floor tile (center x, z) contains this point. */
const inTile = (p: { x: number; z: number } | undefined, x: number, z: number) => !!p && Math.abs(p.x - x) < MODULE / 2 && Math.abs(p.z - z) < MODULE / 2;
const FORKLIFT = PROPS.find((p) => p.id === 'forklift-1');
const PUTAWAY_STAGE = PUTAWAY_STAGE_PALLETS[Math.floor(PUTAWAY_STAGE_PALLETS.length / 2)];

function floorTiles(): Placed[] {
  const tiles: Placed[] = [];
  const westX = X_CENTERS[0];
  const eastX = X_CENTERS[X_CENTERS.length - 1];
  for (const x of X_CENTERS)
    for (const z of Z_CENTERS) {
      if (x === westX && dockAt('west', z)) tiles.push({ id: 'floorEdge', x, z, ry: -PI / 2 });
      else if (x === eastX && dockAt('east', z)) tiles.push({ id: 'floorEdge', x, z, ry: PI / 2 });
      else if (z > MAIN_AISLE.minZ && z < MAIN_AISLE.maxZ) tiles.push({ id: 'floorWalk', x, z: z - MODULE / 4 }, { id: 'floorWalk', x, z: z + MODULE / 4, ry: PI });
      else if (inTile(FORKLIFT, x, z)) tiles.push({ id: 'floorRed', x, z }); // forklift parking
      else if (inTile(PUTAWAY_STAGE, x, z)) tiles.push({ id: 'floorCargo', x, z: z - MODULE / 4 }, { id: 'floorCargo', x, z: z + MODULE / 4 }); // putaway staging
      else tiles.push({ id: 'floorPlain', x, z });
    }
  return tiles;
}

/** Painted zone borders, rack outlines and the office / rest / lobby floors. */
registerKitModel('floorPaint', () => {
  const k = new KitBuilder();
  const y = 0.004;
  const line = (x0: number, z0: number, x1: number, z1: number, color: number = C.yellow, width = 0.1) => {
    const w = Math.abs(x1 - x0) || width;
    const d = Math.abs(z1 - z0) || width;
    k.box(w, 0.006, d, color, (x0 + x1) / 2, y, (z0 + z1) / 2);
  };
  for (const zone of ZONES) {
    const r = zone.rect;
    if (r.minZ >= MAIN_AISLE.maxZ) continue;
    if (r.minX > BOUNDS.minX) line(r.minX, r.minZ, r.minX, Math.min(r.maxZ, MAIN_AISLE.minZ));
    if (r.minZ > BOUNDS.minZ) line(r.minX, r.minZ, r.maxX, r.minZ);
  }
  for (const rack of ALL_RACKS) {
    const hx = rack.depth / 2 + 0.12;
    const hz = rack.length / 2 + (rack.kind === 'STORAGE' ? RACK_GUARD : 0) + 0.12;
    line(rack.x - hx, rack.z - hz, rack.x + hx, rack.z - hz, C.white, 0.06);
    line(rack.x - hx, rack.z + hz, rack.x + hx, rack.z + hz, C.white, 0.06);
    line(rack.x - hx, rack.z - hz, rack.x - hx, rack.z + hz, C.white, 0.06);
    line(rack.x + hx, rack.z - hz, rack.x + hx, rack.z + hz, C.white, 0.06);
  }
  const floor = (id: string, color: number) => {
    const r = ZONES.find((z) => z.id === id)!.rect;
    k.box(r.maxX - r.minX, 0.008, r.maxZ - r.minZ, color, (r.minX + r.maxX) / 2, 0.004, (r.minZ + r.maxZ) / 2);
  };
  floor('OFFICE', 0x8fa6bf);
  floor('REST', 0xc89d6c);
  floor('LOBBY', 0xc9ced4);
  return k.build();
});

/** Plinth under the hall and the yard around it (the yard is 1 m lower: loading-dock height). */
registerKitModel('yard', () => {
  const k = new KitBuilder();
  const w = BOUNDS.maxX - BOUNDS.minX;
  const d = BOUNDS.maxZ - BOUNDS.minZ;
  k.box(w + 0.6, -YARD_Y - 0.02, d + 0.6, C.concrete, 0, (YARD_Y - 0.02) / 2, 0);
  k.box(240, 0.2, 180, 0x1b4580, 0, YARD_Y - 0.1, 0); // the kit viewer's ground colour
  for (const dock of DOCKS.items) {
    const side = dock.side === 'west' ? -1 : 1;
    for (const dz of [-1.9, 1.9]) k.box(12, 0.01, 0.12, C.white, side * (BOUNDS.maxX + 6.5), YARD_Y + 0.006, dock.z + dz);
  }
  return k.build();
});

// ------------------------------------------------------------------ walls

function wallModules(): Placed[] {
  const out: Placed[] = [];
  const north = BOUNDS.minZ - WALL_OFFSET;
  const south = BOUNDS.maxZ + WALL_OFFSET;
  const west = BOUNDS.minX - WALL_OFFSET;
  const east = BOUNDS.maxX + WALL_OFFSET;
  for (const x of X_CENTERS) {
    out.push({ id: 'wallPlain', x, z: north, ry: PI }, { id: 'wallWindow', x, y: WALL_H, z: north, ry: PI });
    const door = Math.abs(x - EMPLOYEE_DOOR.x) < 0.01;
    out.push({ id: door ? 'wallDoor' : 'wallPlain', x, z: south }, { id: 'wallWindow', x, y: WALL_H, z: south });
  }
  for (const z of Z_CENTERS) {
    out.push({ id: dockAt('west', z) ? 'gateOpen' : 'wallPlain', x: west, z, ry: -PI / 2 }, { id: 'wallWindow', x: west, y: WALL_H, z, ry: -PI / 2 });
    out.push({ id: dockAt('east', z) ? 'gateOpen' : 'wallPlain', x: east, z, ry: PI / 2 }, { id: 'wallWindow', x: east, y: WALL_H, z, ry: PI / 2 });
  }
  // Dock edge rails across every open gate.
  for (const d of DOCKS.items) {
    const side = d.side === 'west' ? -1 : 1;
    for (const dz of [-0.85, 0.85]) out.push({ id: 'guardFoot', x: side * (BOUNDS.maxX - 0.25), z: d.z + dz, ry: PI / 2 });
  }
  // Employee entrance: outside stair (its wall side is -z) and a wall lamp.
  out.push({ id: 'entrance', x: EMPLOYEE_DOOR.x, y: YARD_Y, z: BOUNDS.maxZ + 1.22 }, { id: 'lampWall', x: EMPLOYEE_DOOR.x + 1.4, y: 2.1, z: BOUNDS.maxZ + 0.27 });
  return out;
}

function partitionParts(): { id: string; x: number; y: number; z: number; ry: number }[] {
  return WALLS.filter((w) => w.kind === 'partition' || w.kind === 'partitionLintel').map((w) => {
    const alongX = w.box.w >= w.box.d;
    const length = alongX ? w.box.w : w.box.d;
    if (w.kind === 'partition') return { id: partitionId(length, w.box.h), x: w.box.x, y: 0, z: w.box.z, ry: alongX ? 0 : PI / 2 };
    return { id: blockId(length, w.box.h, 0.1, C.frame), x: w.box.x, y: w.box.y, z: w.box.z, ry: alongX ? 0 : PI / 2 };
  });
}

function Placements({ items, cast = true }: { items: Placed[]; cast?: boolean }) {
  return (
    <group>
      {items.map((p, i) => (
        <Kit key={i} id={p.id} position={[p.x, p.y ?? 0, p.z]} rotationY={p.ry ?? 0} cast={cast} />
      ))}
    </group>
  );
}

export function Building() {
  const floor = useMemo(floorTiles, []);
  const walls = useMemo(wallModules, []);
  const partitions = useMemo(partitionParts, []);
  return (
    <group>
      <Placements items={floor} cast={false} />
      <Kit id="floorPaint" cast={false} />
      <Kit id="yard" cast={false} />
      <Placements items={walls} cast={false} />
      <Placements items={partitions} />
    </group>
  );
}

// ------------------------------------------------------------------ ceiling

const SIGN_SPOTS = zoneSignSpots();

/** Tall things a pendant lamp must not hang into (storage racks, the two-storey site office). */
function lampBlocked(x: number, z: number): boolean {
  const clear = 0.6;
  for (const r of ALL_RACKS) {
    if (r.kind !== 'STORAGE') continue;
    if (Math.abs(x - r.x) < r.depth / 2 + clear && Math.abs(z - r.z) < r.length / 2 + RACK_GUARD + clear) return true;
  }
  for (const s of SIGN_SPOTS) if (Math.abs(x - s.x) < s.size[0] / 2 + clear && Math.abs(z - s.z) < clear + 0.2) return true;
  for (const p of PROPS) {
    if (p.h < 3.6 || (p.y ?? 0) < 0) continue;
    if (Math.abs(x - p.x) < p.w / 2 + clear && Math.abs(z - p.z) < p.d / 2 + clear) return true;
  }
  return false;
}

function ceilingParts(): Placed[] {
  const out: Placed[] = [];
  const roofY = WALL_H + 3;
  X_CENTERS.forEach((x, i) => Z_CENTERS.forEach((z, j) => out.push({ id: (i + j) % 2 ? 'roofWindow' : 'roofPlain', x, y: roofY, z })));
  // Pendant lamps, staggered on the 5 m grid; above the storage racks they move into the nearest aisle.
  const aisles = ALL_RACKS.filter((r) => r.kind === 'STORAGE').map((r) => r.x + 1.75);
  X_CENTERS.forEach((x0, i) =>
    Z_CENTERS.forEach((z0) => {
      const z = z0 + (i % 2 ? 1.25 : -1.25);
      let x = x0;
      if (lampBlocked(x, z)) x = aisles.reduce((best, a) => (Math.abs(a - x0) < Math.abs(best - x0) ? a : best), Number.POSITIVE_INFINITY);
      if (Number.isFinite(x) && !lampBlocked(x, z)) out.push({ id: 'lampHang', x, y: 4.45, z });
    }),
  );
  // Ventilation ducts: over the storage cross aisle and over the main aisle (kit modules are 2 m long).
  const n = Math.floor((BOUNDS.maxX - BOUNDS.minX - 3) / 2);
  const x0 = -(n * 2) / 2;
  for (const z of [-12, (MAIN_AISLE.minZ + MAIN_AISLE.maxZ) / 2]) {
    for (let i = 0; i < n; i += 1) out.push({ id: i % 3 === 1 ? 'ductVent' : 'duct', x: x0 + 1 + i * 2, y: 6.45, z, ry: PI / 2 });
    out.push({ id: 'ductEnd', x: x0 - 0.6, y: 6.45, z, ry: -PI / 2 }, { id: 'ductEnd', x: -x0 + 0.6, y: 6.45, z, ry: PI / 2 });
  }
  return out;
}

/** Roof, lamps and ducts: never cast shadows (the sun would put the whole hall in shade). */
export function Ceiling() {
  const parts = useMemo(ceilingParts, []);
  return (
    <StaticMerge>
      <Placements items={parts} cast={false} />
    </StaticMerge>
  );
}
