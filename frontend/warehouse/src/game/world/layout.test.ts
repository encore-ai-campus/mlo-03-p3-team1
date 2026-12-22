import { describe, expect, it } from 'vitest';
import locationCenters from '../../data/fixtures/location-centers.json';
import inventorySeed from '../../data/seed/inventory.json';
import sharedLayout from '../../data/warehouse-layout.json';
import { getNavGrid } from '../navigation/navigation';
import { CONVEYOR_SPEED, INBOUND_ROUTE, outboundRoute, routeLength } from './conveyors';
import { boxRect, distanceToRect, type Vec2 } from './geometry';
import { INTERACTABLES, OBSTACLES, PLAYER_SPAWN, PROPS, REST_SEATS, SPOTS, zoneAt } from './layout';
import { ZONES } from './layoutData';
import { PICK_SHELVES, SLOT_BY_CODE, SLOTS, STORAGE_RACKS } from './racks';

const nav = getNavGrid();
const spawn: Vec2 = { x: PLAYER_SPAWN.x, z: PLAYER_SPAWN.z };

function reachable(to: Vec2): boolean {
  const path = nav.findPath(spawn, to);
  if (!path || path.length === 0) return false;
  const last = path[path.length - 1];
  return Math.hypot(last.x - to.x, last.z - to.z) < 0.75;
}

function allSpots(): [string, Vec2][] {
  const out: [string, Vec2][] = [];
  for (const [key, value] of Object.entries(SPOTS)) {
    if (Array.isArray(value)) value.forEach((v, i) => out.push([`${key}[${i}]`, v]));
    else if ('x' in value) out.push([key, value as Vec2]);
    else for (const [k, v] of Object.entries(value as Record<string, Vec2>)) out.push([`${key}.${k}`, v]);
  }
  return out;
}

describe('warehouse layout', () => {
  it('has 10 storage racks × 5 levels × 4 bays = 200 locations (the PRD 400, halved with the storage zone)', () => {
    expect(STORAGE_RACKS).toHaveLength(10);
    expect(SLOTS.filter((s) => s.kind === 'STORAGE')).toHaveLength(200);
    expect(PICK_SHELVES).toHaveLength(6);
    expect(new Set(SLOTS.map((s) => s.code)).size).toBe(SLOTS.length);
  });

  it('has 8 business zones plus the lobby, without overlaps', () => {
    expect(ZONES.map((z) => z.id).sort()).toEqual(['INSPECTION', 'LOBBY', 'OFFICE', 'PACKING', 'PICKING', 'RECEIVING', 'REST', 'SHIPPING', 'STORAGE'].sort());
    for (const a of ZONES)
      for (const b of ZONES) {
        if (a === b) continue;
        const overlap = Math.min(a.rect.maxX, b.rect.maxX) - Math.max(a.rect.minX, b.rect.minX) > 0.01 && Math.min(a.rect.maxZ, b.rect.maxZ) - Math.max(a.rect.minZ, b.rect.minZ) > 0.01;
        expect(overlap, `${a.id} overlaps ${b.id}`).toBe(false);
      }
  });

  it('spawns the player on a walkable cell in the lobby', () => {
    expect(nav.isWalkable(spawn)).toBe(true);
    expect(zoneAt(spawn)).toBe('LOBBY');
  });

  it('can walk from the entrance to every zone', () => {
    for (const zone of ZONES) {
      const c = { x: (zone.rect.minX + zone.rect.maxX) / 2, z: (zone.rect.minZ + zone.rect.maxZ) / 2 };
      const target = nav.nearestWalkable(c, 12);
      expect(target, `${zone.id} has no walkable cell`).not.toBeNull();
      expect(zoneAt(target!), `${zone.id} center snapped outside the zone`).toBe(zone.id);
      expect(reachable(target!), `${zone.id} unreachable`).toBe(true);
    }
  });

  it('every NPC work spot is walkable and reachable', () => {
    for (const [name, p] of allSpots()) {
      expect(nav.isWalkable(p), `${name} (${p.x}, ${p.z}) is blocked`).toBe(true);
      expect(reachable(p), `${name} unreachable`).toBe(true);
    }
  });

  it('every rack/pick location has a reachable approach point', () => {
    for (const slot of SLOTS) {
      const ok = slot.approaches.some((a) => nav.isWalkable(a) && reachable(a));
      expect(ok, `${slot.code} has no reachable approach`).toBe(true);
    }
  });

  it('every rest seat approach is reachable', () => {
    expect(REST_SEATS.length).toBeGreaterThanOrEqual(8);
    for (const s of REST_SEATS) expect(reachable(s.approach), s.id).toBe(true);
  });

  it('every interactable can be reached within its interaction range', () => {
    for (const def of INTERACTABLES) {
      const c = { x: (def.rect.minX + def.rect.maxX) / 2, z: (def.rect.minZ + def.rect.maxZ) / 2 };
      const near = nav.nearestWalkable(c, def.range + 1.5);
      expect(near, `${def.id} has no walkable cell nearby`).not.toBeNull();
      expect(distanceToRect(near!, def.rect), `${def.id} out of range`).toBeLessThanOrEqual(def.range);
      expect(reachable(near!), `${def.id} unreachable`).toBe(true);
    }
  });

  it('colliding props do not overlap racks', () => {
    const racks = OBSTACLES.filter((o) => o.kind === 'rack').map((o) => boxRect(o.box));
    for (const prop of PROPS.filter((p) => p.collide !== false && (p.y ?? 0) < 1.5)) {
      const r = { minX: prop.x - prop.w / 2, maxX: prop.x + prop.w / 2, minZ: prop.z - prop.d / 2, maxZ: prop.z + prop.d / 2 };
      for (const k of racks) {
        const overlap = Math.min(r.maxX, k.maxX) > Math.max(r.minX, k.minX) && Math.min(r.maxZ, k.maxZ) > Math.max(r.minZ, k.minZ);
        expect(overlap, `${prop.id} overlaps a rack`).toBe(false);
      }
    }
  });

  it('seed inventory only uses known locations and totals 10,000 units', () => {
    const rows = inventorySeed as { location_code: string; quantity: number }[];
    const codes = new Set(SLOTS.map((s) => s.code));
    for (const r of rows) expect(codes.has(r.location_code), r.location_code).toBe(true);
    expect(rows.reduce((s, r) => s + r.quantity, 0)).toBe(10000);
  });

  it('the WMS conveyor transit times match the conveyor routes (shared conveyorTransitSeconds)', () => {
    const shared = sharedLayout.conveyorTransitSeconds as Record<string, number | string>;
    expect(routeLength(INBOUND_ROUTE) / CONVEYOR_SPEED).toBeCloseTo(shared.inbound as number, 2);
    for (const dock of ['OUT-01', 'OUT-02', 'OUT-03']) expect(routeLength(outboundRoute(dock)) / CONVEYOR_SPEED, dock).toBeCloseTo(shared[dock] as number, 2);
  });

  it('places locations at the reference coordinates (data/fixtures/location-centers.json)', () => {
    for (const loc of locationCenters.locations) {
      const slot = SLOT_BY_CODE.get(loc.code);
      expect(slot, loc.code).toBeDefined();
      expect(slot!.x, `${loc.code}.x`).toBeCloseTo(loc.x, 6);
      expect(slot!.y, `${loc.code}.y`).toBeCloseTo(loc.y, 6);
      expect(slot!.z, `${loc.code}.z`).toBeCloseTo(loc.z, 6);
    }
  });
});
