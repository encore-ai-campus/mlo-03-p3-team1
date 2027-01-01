/**
 * Which units on the racks a real order takes. Boxes promised to a transfer are never touched, and loose
 * units go first, so as many whole boxes as possible stay for transfers. Pure functions.
 */
import { BOX_UNITS } from '../center/link';
import type { InventoryRecord } from '../domain/types';
import { SLOTS, SLOT_BY_CODE, type SlotDef } from '../game/world/racks';

type Allocations = Record<string, { location: string; quantity: number }>;
type Inventory = Record<string, InventoryRecord>;

/**
 * Units promised to transfer boxes, per location. Only boxes a worker already has a location for: those still
 * waiting for one are not in here. `CenterOperations.availableBoxes` counts every open box of a product.
 */
export function promisedAt(allocations: Allocations): Record<string, number> {
  const promised: Record<string, number> = {};
  for (const a of Object.values(allocations)) promised[a.location] = (promised[a.location] ?? 0) + a.quantity;
  return promised;
}

/** Places with units of the SKU nobody was promised. `loose`: those that are not part of a whole box. */
function places(inventory: Inventory, allocations: Allocations, sku: string) {
  const promised = promisedAt(allocations);
  return Object.values(inventory).flatMap((r) => {
    const slot = SLOT_BY_CODE.get(r.locationCode);
    const free = r.quantity - (promised[r.locationCode] ?? 0);
    // Transfers take their boxes from storage only: everything on a pick shelf is loose.
    return slot && r.sku === sku && free > 0 ? [{ slot, free, loose: slot.kind === 'PICK' ? free : free % BOX_UNITS }] : [];
  });
}

/**
 * Where a worker goes for a line: a place with enough loose units, else one with enough units; pick
 * shelves, then levels 1–2, then the upper levels; the fullest first. There is always a place, even if
 * the racks on screen hold too few: the ledger set the units aside.
 */
export function shipmentSlot(inventory: Inventory, allocations: Allocations, sku: string, quantity: number): SlotDef {
  const rank = ({ slot }: { slot: SlotDef }) => (slot.kind === 'PICK' ? 0 : slot.level <= 2 ? 1 : 2);
  const fullest = places(inventory, allocations, sku).sort((a, b) => b.free - a.free);
  const ranked = [...fullest].sort((a, b) => rank(a) - rank(b));
  const place = ranked.find((p) => p.loose >= quantity) ?? ranked.find((p) => p.free >= quantity) ?? fullest[0];
  return place?.slot ?? SLOTS.find((s) => s.kind === 'PICK')!;
}

/** Units to take per location for a line picked at `visited`; fewer than `quantity` when the racks hold too few. */
export function shipmentUnits(inventory: Inventory, allocations: Allocations, sku: string, quantity: number, visited: string): Map<string, number> {
  const from = places(inventory, allocations, sku).sort((a, b) => Number(b.slot.code === visited) - Number(a.slot.code === visited));
  const taken = new Map<string, number>();
  let left = quantity;
  const take = (code: string, units: number) => {
    const n = Math.min(left, units);
    if (n <= 0) return;
    taken.set(code, (taken.get(code) ?? 0) + n);
    left -= n;
  };
  for (const p of from) take(p.slot.code, p.loose);
  for (const p of from) take(p.slot.code, p.free - p.loose);
  return taken;
}
