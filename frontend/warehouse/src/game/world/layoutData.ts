import raw from '../../data/warehouse-layout.json';
import type { ZoneId } from '../../domain/types';
import type { Rect } from './geometry';

/** Typed view over src/data/warehouse-layout.json. */
export interface ZoneDef {
  id: ZoneId;
  code: string;
  name: string;
  nameEn: string;
  rect: Rect;
  color: string;
  accent: string;
}

export interface RackGridDef {
  zone: ZoneId;
  prefix: string;
  perRow: number;
  rowCenterZ: number[];
  firstX: number;
  spacingX: number;
  depth: number;
  bays: number;
  bayWidth: number;
  levels: number;
  levelHeight: number;
  /** Deck height of level 1 (the pallet / bin stands on it). */
  firstLevelY: number;
  capacity: number;
}

export interface DockDef {
  id: string;
  zone: ZoneId;
  side: 'west' | 'east';
  z: number;
}

interface LayoutJson {
  warehouse: { code: string; name: string; width: number; depth: number; height: number };
  zones: ZoneDef[];
  mainAisle: { minZ: number; maxZ: number };
  storage: {
    zone: ZoneId;
    rackPrefix: string;
    racksPerRow: number;
    rowCenterZ: number[];
    firstRackX: number;
    rackSpacingX: number;
    rackDepth: number;
    baysPerRack: number;
    bayWidth: number;
    levels: number;
    levelHeight: number;
    firstLevelY?: number;
    locationCapacity: number;
  };
  picking: {
    zone: ZoneId;
    shelfPrefix: string;
    shelvesPerRow: number;
    rowCenterZ: number[];
    firstShelfX: number;
    shelfSpacingX: number;
    shelfDepth: number;
    baysPerShelf: number;
    bayWidth: number;
    levels: number;
    levelHeight: number;
    firstLevelY?: number;
    locationCapacity: number;
  };
  docks: { doorWidth: number; doorHeight: number; items: DockDef[] };
  employeeDoor: { x: number; width: number };
  spawn: { x: number; z: number; rotationY: number };
}

const json = raw as unknown as LayoutJson;

/** Deck height of level 1 when the layout does not set `firstLevelY` (same default as backend/app/layout.py). */
const DEFAULT_FIRST_LEVEL_Y = 0.12;

export const LAYOUT_JSON = json;

export const WAREHOUSE = json.warehouse;
export const BOUNDS: Rect = {
  minX: -json.warehouse.width / 2,
  maxX: json.warehouse.width / 2,
  minZ: -json.warehouse.depth / 2,
  maxZ: json.warehouse.depth / 2,
};
export const ZONES: ZoneDef[] = json.zones;
export const MAIN_AISLE = json.mainAisle;
export const DOCKS = json.docks;
export const EMPLOYEE_DOOR = json.employeeDoor;
export const SPAWN = json.spawn;

export const STORAGE_GRID: RackGridDef = {
  zone: json.storage.zone,
  prefix: json.storage.rackPrefix,
  perRow: json.storage.racksPerRow,
  rowCenterZ: json.storage.rowCenterZ,
  firstX: json.storage.firstRackX,
  spacingX: json.storage.rackSpacingX,
  depth: json.storage.rackDepth,
  bays: json.storage.baysPerRack,
  bayWidth: json.storage.bayWidth,
  levels: json.storage.levels,
  levelHeight: json.storage.levelHeight,
  firstLevelY: json.storage.firstLevelY ?? DEFAULT_FIRST_LEVEL_Y,
  capacity: json.storage.locationCapacity,
};

export const PICK_GRID: RackGridDef = {
  zone: json.picking.zone,
  prefix: json.picking.shelfPrefix,
  perRow: json.picking.shelvesPerRow,
  rowCenterZ: json.picking.rowCenterZ,
  firstX: json.picking.firstShelfX,
  spacingX: json.picking.shelfSpacingX,
  depth: json.picking.shelfDepth,
  bays: json.picking.baysPerShelf,
  bayWidth: json.picking.bayWidth,
  levels: json.picking.levels,
  levelHeight: json.picking.levelHeight,
  firstLevelY: json.picking.firstLevelY ?? DEFAULT_FIRST_LEVEL_Y,
  capacity: json.picking.locationCapacity,
};

export const zoneById = (id: ZoneId): ZoneDef => {
  const zone = ZONES.find((z) => z.id === id);
  if (!zone) throw new Error(`Unknown zone ${id}`);
  return zone;
};
