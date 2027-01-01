/** Puts ledger quantities on the 3D racks. Pure functions: no clock, network or store. */
import type { InventoryRecord } from '../domain/types';
import { PICK_GRID, STORAGE_GRID } from '../game/world/layoutData';
import { SLOTS } from '../game/world/racks';
import type { LocalWmsState } from '../mock/localWms';
import { BOX_UNITS, type Transfer } from './link';

type WmsWork = Pick<LocalWmsState, 'orderStatus' | 'asnReceived' | 'putawayQueue'>;
type Inventory = Record<string, InventoryRecord>;

const SLOT_UNITS = Math.floor(STORAGE_GRID.capacity / BOX_UNITS) * BOX_UNITS;

/** Storage locations never filled from the ledger: arriving boxes need somewhere to go. */
export const PUTAWAY_RESERVE = 20;

/** Every level fills evenly, so workers on foot (levels 1–2) and the forklift both keep free locations. */
const STORAGE_CODES = (() => {
  const { levels } = STORAGE_GRID;
  const slots = SLOTS.filter((s) => s.kind === 'STORAGE');
  const bays = [...new Set(slots.map((s) => `${s.rackId}/${s.bay}`))];
  const at = new Map(slots.map((s) => [`${s.rackId}/${s.bay}/${s.level}`, s.code]));
  return Array.from({ length: levels }, (_, pass) => bays.map((bay, i) => at.get(`${bay}/${((i + pass) % levels) + 1}`)!)).flat().slice(0, -PUTAWAY_RESERVE);
})();
const PICK_CODES = SLOTS.filter((s) => s.kind === 'PICK').map((s) => s.code);

/**
 * Units of each SKU that stand on the racks. The ledger moves when a truck is requested, the boxes
 * later: inbound boxes not put away yet are not on the racks, outbound boxes not picked yet still are.
 * `picked`: units per SKU taken for real orders that the ledger still counts.
 */
export function rackTargets(skus: Iterable<string>, ledger: (sku: string) => number, centerId: string, transfers: Transfer[], wms: WmsWork, picked: Record<string, number> = {}): Map<string, number> {
  const targets = new Map([...skus].map((sku) => [sku, ledger(sku)]));
  const add = (sku: string, units: number) => {
    if (targets.has(sku)) targets.set(sku, targets.get(sku)! + units);
  };
  for (const t of transfers) {
    if (t.to === centerId) {
      for (const sku of new Set(t.boxes.map((b) => b.sku))) {
        const boxes = t.boxes.filter((b) => b.sku === sku);
        const received = Math.max(wms.asnReceived[t.id]?.[sku] ?? 0, boxes.filter((b) => b.unloaded).length * BOX_UNITS);
        add(sku, received - boxes.length * BOX_UNITS);
      }
    }
    if (t.from === centerId && t.status === 'RESERVED') {
      for (const b of t.boxes) if (!b.loaded && ['PENDING', 'ALLOCATED'].includes(wms.orderStatus[b.id] ?? 'PENDING')) add(b.sku, BOX_UNITS);
    }
  }
  for (const carton of wms.putawayQueue) add(carton.sku, -carton.quantity);
  for (const [sku, units] of Object.entries(picked)) add(sku, -units);
  for (const [sku, units] of targets) targets.set(sku, Math.max(0, units));
  return targets;
}

/**
 * Inventory with every SKU of `targets` at its quantity; other SKUs stay as they are. A changed SKU is
 * laid out again as whole boxes in storage plus loose units on a pick shelf, so no box is ever broken
 * up while boxes are still promised. `promised` (units per location) stays where it is.
 * Returns the same object when nothing changes; stock without a free location is left out.
 */
export function stockRacks(inventory: Inventory, targets: Map<string, number>, promised: Record<string, number>): Inventory {
  const total = new Map<string, number>();
  for (const r of Object.values(inventory)) total.set(r.sku, (total.get(r.sku) ?? 0) + r.quantity);
  const changed = [...targets].filter(([sku, units]) => (total.get(sku) ?? 0) !== units);
  if (changed.length === 0) return inventory;

  const next = { ...inventory };
  const before = new Map<string, string[]>();
  // Take all changed SKUs off first: a shrinking one may free the room a growing one needs.
  const rest = new Map(changed);
  for (const [sku] of changed) {
    const codes = Object.values(inventory).filter((r) => r.sku === sku).map((r) => r.locationCode);
    before.set(sku, codes);
    for (const code of codes) {
      const keep = Math.min(promised[code] ?? 0, inventory[code].quantity, rest.get(sku)!);
      rest.set(sku, rest.get(sku)! - keep);
      if (keep > 0) next[code] = { ...inventory[code], quantity: keep };
      else delete next[code];
    }
  }
  const put = (sku: string, units: number, codes: string[], capacity: number): number => {
    let left = units;
    for (const code of codes) {
      if (left <= 0) break;
      const held = next[code];
      if (held && held.quantity > 0 && held.sku !== sku) continue;
      const quantity = held?.sku === sku ? held.quantity : 0;
      const n = Math.min(left, capacity - quantity);
      if (n <= 0) continue;
      next[code] = { locationCode: code, sku, quantity: quantity + n };
      left -= n;
    }
    return left;
  };
  for (const [sku] of changed) {
    const units = rest.get(sku)!;
    const own = before.get(sku)!;
    const loose = units % BOX_UNITS;
    put(sku, units - loose, [...own.filter((c) => !c.startsWith('P')), ...STORAGE_CODES], SLOT_UNITS);
    const left = put(sku, loose, [...own.filter((c) => c.startsWith('P')), ...PICK_CODES], PICK_GRID.capacity);
    put(sku, left, STORAGE_CODES, STORAGE_GRID.capacity);
  }
  return next;
}
