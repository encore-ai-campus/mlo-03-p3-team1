import type { ZoneId } from '../../domain/types';
import type { Box, Vec2 } from './geometry';
import { PICK_GRID, STORAGE_GRID, type RackGridDef } from './layoutData';

export type RackKind = 'STORAGE' | 'PICK';

/** A rack (storage) or shelf (picking) running along the z axis. */
export interface RackDef {
  id: string; // A01, P03
  kind: RackKind;
  zone: ZoneId;
  x: number;
  z: number;
  length: number; // along z
  depth: number; // along x
  height: number;
  bays: number;
  levels: number;
  bayWidth: number;
  levelHeight: number;
  firstLevelY: number;
  capacity: number;
}

/** One location (slot) of a rack. Its code matches the backend `locations.code` (A01-01-01 = rack-level-bay). */
export interface SlotDef {
  code: string;
  rackId: string;
  kind: RackKind;
  level: number;
  bay: number;
  /** Center of the slot volume. */
  x: number;
  y: number;
  z: number;
  /** Top of the shelf deck the goods stand on. */
  deckY: number;
  /** Aisle-side standing points (west / east of the rack). */
  approaches: [Vec2, Vec2];
}

function buildRacks(grid: RackGridDef, kind: RackKind): RackDef[] {
  const racks: RackDef[] = [];
  grid.rowCenterZ.forEach((rowZ, row) => {
    for (let i = 0; i < grid.perRow; i += 1) {
      const number = row * grid.perRow + i + 1;
      racks.push({
        id: `${grid.prefix}${String(number).padStart(2, '0')}`,
        kind,
        zone: grid.zone,
        x: grid.firstX + i * grid.spacingX,
        z: rowZ,
        length: grid.bays * grid.bayWidth,
        depth: grid.depth,
        height: grid.firstLevelY + grid.levels * grid.levelHeight - 0.1,
        bays: grid.bays,
        levels: grid.levels,
        bayWidth: grid.bayWidth,
        levelHeight: grid.levelHeight,
        firstLevelY: grid.firstLevelY,
        capacity: grid.capacity,
      });
    }
  });
  return racks;
}

export const STORAGE_RACKS = buildRacks(STORAGE_GRID, 'STORAGE');
export const PICK_SHELVES = buildRacks(PICK_GRID, 'PICK');
export const ALL_RACKS = [...STORAGE_RACKS, ...PICK_SHELVES];

/** Distance from the rack face where a worker stands to reach a slot. */
export const APPROACH_GAP = 1.1;

export function bayCenterZ(rack: RackDef, bay: number): number {
  return rack.z - rack.length / 2 + rack.bayWidth * (bay - 0.5);
}

export function deckY(rack: RackDef, level: number): number {
  return rack.firstLevelY + (level - 1) * rack.levelHeight;
}

export function locationCode(rackId: string, level: number, bay: number): string {
  return `${rackId}-${String(level).padStart(2, '0')}-${String(bay).padStart(2, '0')}`;
}

function buildSlots(racks: RackDef[]): SlotDef[] {
  const slots: SlotDef[] = [];
  for (const rack of racks) {
    for (let level = 1; level <= rack.levels; level += 1) {
      for (let bay = 1; bay <= rack.bays; bay += 1) {
        const z = bayCenterZ(rack, bay);
        const deck = deckY(rack, level);
        const half = rack.depth / 2 + APPROACH_GAP;
        slots.push({
          code: locationCode(rack.id, level, bay),
          rackId: rack.id,
          kind: rack.kind,
          level,
          bay,
          x: rack.x,
          y: deck + rack.levelHeight / 2,
          z,
          deckY: deck,
          approaches: [
            { x: rack.x - half, z },
            { x: rack.x + half, z },
          ],
        });
      }
    }
  }
  return slots;
}

export const SLOTS: SlotDef[] = buildSlots(ALL_RACKS);
export const SLOT_BY_CODE = new Map(SLOTS.map((s) => [s.code, s]));
export const RACK_BY_ID = new Map(ALL_RACKS.map((r) => [r.id, r]));

/** Rack end guards (kit `guardFoot`) stand this far beyond each end of a storage rack. */
export const RACK_GUARD = 0.3;

/** Collision footprint: the frame plus the end guards of storage racks. */
export function rackBox(rack: RackDef): Box {
  const guard = rack.kind === 'STORAGE' ? RACK_GUARD * 2 : 0;
  return { x: rack.x, y: rack.height / 2, z: rack.z, w: rack.depth, h: rack.height, d: rack.length + guard };
}

/** Footprint of one bay (all levels), used as the interaction target of a rack bay. */
export function bayBox(rack: RackDef, bay: number): Box {
  return { x: rack.x, y: rack.height / 2, z: bayCenterZ(rack, bay), w: rack.depth, h: rack.height, d: rack.bayWidth };
}
