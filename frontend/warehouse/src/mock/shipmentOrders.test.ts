import { beforeEach, describe, expect, it } from 'vitest';
import { memoryStore } from '../center/link';
import { restoreCenter, saveCenter } from '../center/persistence';
import type { Order } from '../domain/types';
import { getNavGrid } from '../game/navigation/navigation';
import { NpcManager } from '../game/npc/NpcManager';
import type { PathFinder } from '../game/npc/types';
import { buildNpcProfiles } from '../game/services';
import { PlayerWork, type WorkTarget } from '../game/work/PlayerWork';
import { zoneAt } from '../game/world/layout';
import { SLOTS, SLOT_BY_CODE } from '../game/world/racks';
import { LocalPlayerPort } from '../wms/playerPort';
import { LocalTaskSource } from './localTaskSource';
import { createLocalWms } from './localWms';
import { loadSeedDataset } from './seed';

const SKU = 'COS-1001';
const OTHER = 'COS-1002';
const L = 'ORD-2256327';

/** A center with its crew and clock; `blocked` closes every path. */
function rig(npcCount = 6) {
  const clock = { t: 1_000_000 };
  const random = () => 0.42;
  const wms = createLocalWms(() => clock.t, random);
  const dataset = loadSeedDataset();
  wms.getState().load(dataset, { connected: true });
  wms.getState().setDocks({ 'OUT-03': 'PARCEL' });
  const tasks = new LocalTaskSource(wms, random);
  const grid = getNavGrid();
  const way = { blocked: false };
  const nav: PathFinder = {
    findPath: (a, b) => (way.blocked ? null : grid.findPath(a, b)),
    isWalkable: (p) => grid.isWalkable(p),
    lineOfSight: (a, b) => grid.lineOfSight(a, b),
  };
  const npcs = new NpcManager(buildNpcProfiles(dataset.npcs, npcCount, tasks, grid), nav, tasks, zoneAt, random);
  const port = new LocalPlayerPort(wms, tasks, 'ME');
  const work = new PlayerWork(wms, port, { actor: 'ME', onDuty: () => true, now: () => clock.t, random });
  const run = (seconds: number, done: () => boolean = () => false) => {
    for (let i = 0; i < seconds * 10 && !done(); i += 1) {
      clock.t += 0.1;
      npcs.update(0.1, null);
    }
    return done();
  };
  return { clock, wms, tasks, npcs, way, port, work, run };
}

let r: ReturnType<typeof rig>;
beforeEach(() => {
  r = rig();
});
const wms = () => r.wms.getState();
const order = (orderNumber = L, items: Order['items'] = [{ sku: SKU, quantity: 2 }]): Order => ({
  orderNumber,
  status: 'PENDING',
  priority: 1,
  items,
  shipment: { id: 5, dock: 'OUT-03' },
});
const attach = (status: 'PENDING' | 'PICKED' | 'PACKED', orderNumber = L) => wms().attachShipment(order(orderNumber), status);
const face = (sku = SKU) => r.tasks.shipmentSlot(sku, 2).code;
const confirmPick = (orderNumber: string, quantity = 2, sku = SKU) => wms().apply({ type: 'PICK_CONFIRMED', orderNumber, locationCode: face(sku), sku, quantity }, 'N');
const pick = (orderNumber: string) => {
  wms().reserveOrder('N');
  confirmPick(orderNumber);
  wms().apply({ type: 'PICKING_COMPLETED', orderNumber }, 'N');
};
const pack = (orderNumber: string) => {
  wms().apply({ type: 'PACK_TOTE_TAKEN', orderNumber }, 'N');
  wms().apply({ type: 'PACKING_COMPLETED', orderNumber, station: 'PACK-01' }, 'N');
  r.clock.t += 120; // the conveyor
};
const transfer = (n: number, sku = SKU): Order => ({ orderNumber: `TR-0001-0${n}`, status: 'PENDING', priority: 1, items: [{ sku, quantity: 20 }], transfer: { id: 'TR-0001', dock: 'OUT-01', to: '대구' } });
const units = (sku: string) => Object.values(wms().inventory).reduce((s, x) => s + (x.sku === sku ? x.quantity : 0), 0);
const empty = (sku: string) => r.wms.setState({ inventory: Object.fromEntries(Object.entries(wms().inventory).filter(([, x]) => x.sku !== sku)) });
const packer = () => r.npcs.snapshots().find((n) => n.job === 'PACKING')!;
const prompt = (kind: 'PICK_CART' | 'PACK_IN' | 'SHIPPING_DOCK') => r.work.prompt({ kind, entityId: kind === 'SHIPPING_DOCK' ? 'OUT-03' : undefined } as WorkTarget);

describe('real orders on the floor', () => {
  it('holds the tote and the parcel until the server confirmed the step', () => {
    attach('PENDING');
    pick(L);
    expect(wms().reservePackTote('N')).toBeNull();
    wms().openStage(L);
    expect(wms().reservePackTote('N')?.orderNumber).toBe(L);
    pack(L);
    expect(wms().reserveParcel('N')).toBeNull();
    wms().openStage(L);
    expect(wms().reserveParcel('N')).toMatchObject({ orderNumber: L, dock: 'OUT-03' });
  });

  it('starts where the server is: a step it confirmed already is not held', () => {
    attach('PICKED');
    expect(wms().orderStatus[L]).toBe('PICKED');
    expect(wms().shipmentPicks[L]).toEqual({ [SKU]: 2 });
    expect(wms().reservePackTote('N')?.orderNumber).toBe(L);
    attach('PACKED', `${L}-2`);
    expect(wms().reserveParcel('N')?.orderNumber).toBe(`${L}-2`);
    expect(wms().reserveOrder('N')).toBeNull(); // neither has to be picked again
  });

  it('goes before the boxes of a transfer', () => {
    wms().addOrders([transfer(1), transfer(2)]);
    attach('PENDING');
    expect(wms().reserveOrder('N')?.orderNumber).toBe(L);
    expect(wms().reserveOrder('N')?.orderNumber).toBe('TR-0001-01');
    expect(wms().reserveOrder('N')?.orderNumber).toBe('TR-0001-02');
    expect(wms().reserveOrder('N')).toBeNull();
  });

  it('is not blocked by a transfer box that cannot be picked', () => {
    empty(OTHER);
    wms().addOrders([transfer(1, OTHER)]);
    r.run(20);
    attach('PENDING');
    expect(r.run(300, () => wms().orderStatus[L] === 'PICKED')).toBe(true);
    expect(wms().orderStatus['TR-0001-01']).toBe('PENDING');
  });

  it('starts the step again when a worker gives up', () => {
    attach('PENDING');
    wms().reserveOrder('N');
    confirmPick(L);
    expect(wms().shipmentPicks[L]).toEqual({ [SKU]: 2 });
    wms().releaseOrder(L);
    expect(wms().orderStatus[L]).toBe('PENDING');
    expect(wms().shipmentPicks[L]).toBeUndefined();
    expect(wms().reserveOrder('N')?.orderNumber).toBe(L);
  });

  it('is picked even when the racks on screen hold none of it', () => {
    empty(SKU);
    const others = Object.fromEntries(Object.entries(wms().inventory).map(([k, v]) => [k, v.quantity]));
    attach('PENDING');
    expect(r.run(300, () => wms().orderStatus[L] === 'PICKED')).toBe(true);
    expect(wms().shipmentPicks[L]).toEqual({ [SKU]: 2 });
    expect(Object.fromEntries(Object.entries(wms().inventory).map(([k, v]) => [k, v.quantity]))).toEqual(others);
  });

  it('adds up the lines of one product that comes from two lots', () => {
    const before = units(SKU);
    wms().attachShipment(order(L, [{ sku: SKU, quantity: 2, lot: { code: 'A', expiresOn: null } }, { sku: SKU, quantity: 1, lot: { code: 'B', expiresOn: '2027-08-31' } }]), 'PENDING');
    expect(r.run(300, () => wms().orderStatus[L] === 'PICKED')).toBe(true);
    expect(wms().shipmentPicks[L]).toEqual({ [SKU]: 3 });
    expect(units(SKU)).toBe(before - 3);
  });

  it('puts the tote back at PACK-IN when a packer finds no way', () => {
    attach('PICKED');
    // The way is closed while the packer takes the tote: the next step starts with it in hand.
    expect(r.run(300, () => packer().stepLabel?.includes('토트 집기') === true)).toBe(true);
    r.way.blocked = true;
    expect(r.run(10, () => packer().state === 'ERROR' && packer().carry === 'tote')).toBe(true);
    expect(r.run(30, () => packer().carry === null)).toBe(true);
    expect(wms().packQueue).toMatchObject([{ orderNumber: L, taken: false, reservedBy: null }]);
    expect(wms().orderStatus[L]).toBe('PICKED');
    r.way.blocked = false;
    expect(r.run(300, () => wms().orderStatus[L] === 'PACKED')).toBe(true);
  });

  it('puts the parcel back on its chute when a shipper finds no way', () => {
    attach('PACKED');
    const shipper = () => r.npcs.snapshots().find((n) => n.job === 'SHIPPING')!;
    expect(r.run(300, () => shipper().carry === 'parcel')).toBe(true);
    r.way.blocked = true;
    expect(r.run(60, () => shipper().taskType === null)).toBe(true);
    expect(wms().shipQueue).toMatchObject([{ orderNumber: L, taken: false, reservedBy: null }]);
    r.way.blocked = false;
    expect(r.run(300, () => wms().orderStatus[L] === 'SHIPPED')).toBe(true);
  });

  it('ignores late reports of an order that was taken off the floor', () => {
    attach('PICKED');
    expect(r.run(300, () => packer().carry === 'tote')).toBe(true);
    const snapshot = () => ({ inventory: wms().inventory, packQueue: wms().packQueue, shipQueue: wms().shipQueue, counters: wms().counters });
    const before = snapshot();
    wms().dropOrder(L);
    r.run(0.1);
    expect(packer()).toMatchObject({ carry: null, taskType: null });
    r.run(60);
    wms().apply({ type: 'PACKING_COMPLETED', orderNumber: L, station: 'PACK-01' }, 'N');
    expect(snapshot()).toEqual({ ...before, packQueue: [] });
    attach('PICKED', `${L}-2`);
    expect(r.run(300, () => wms().orderStatus[`${L}-2`] === 'PACKED')).toBe(true);
  });

  it('forgets everything about an order that is dropped; no other order is skipped', () => {
    wms().addOrders([transfer(1), transfer(2)]);
    wms().reserveOrder('N');
    attach('PENDING');
    wms().dropOrder(L); // still waiting behind the cursor
    attach('PENDING', `${L}-2`);
    wms().reserveOrder('N');
    confirmPick(`${L}-2`);
    wms().dropOrder(`${L}-2`); // already taken
    const s = wms();
    expect(s.orders.map((o) => o.orderNumber)).toEqual(['TR-0001-01', 'TR-0001-02']);
    expect(Object.keys({ ...s.orderStatus, ...s.orderReservedBy, ...s.shipmentPicks }).filter((k) => k.startsWith('ORD'))).toEqual([]);
    expect(s.reserveOrder('N')?.orderNumber).toBe('TR-0001-02');
  });

  it('is left alone by the player while the crew ships it', () => {
    attach('PENDING');
    expect(r.port.claimPicking()).toHaveProperty('refusal');
    expect(prompt('PICK_CART')).toBe('피킹할 박스 없음');
    wms().addOrders([transfer(1)]);
    expect(prompt('PICK_CART')).toContain('피킹 카트 연결');
    expect(r.port.claimPicking()).toMatchObject({ unit: { orderNumber: 'TR-0001-01' } });
    attach('PICKED', `${L}-2`);
    expect(r.port.claimPacking()).toHaveProperty('refusal');
    expect(prompt('PACK_IN')).toContain('없음');
    attach('PACKED', `${L}-3`);
    expect(r.port.claimShipping('OUT-03')).toHaveProperty('refusal');
    expect(prompt('SHIPPING_DOCK')).toBeNull();
    wms().addOrders([transfer(2)]);
    expect(wms().reserveOrder('N')?.orderNumber).toBe(L); // still there for the crew
  });

  it('is not saved with the center', () => {
    const storage = memoryStore();
    wms().addOrders([transfer(1)]);
    attach('PICKED');
    attach('PACKED', `${L}-2`);
    attach('PENDING', `${L}-3`);
    saveCenter(storage, 'DC-01', r.wms);
    const again = rig(0).wms;
    restoreCenter(storage, 'DC-01', again, [{ id: 'TR-0001' } as never], r.clock.t);
    const s = again.getState();
    expect(s.orders.map((o) => o.orderNumber)).toEqual(['TR-0001-01']);
    expect([...s.packQueue, ...s.shipQueue]).toEqual([]);
    expect(s.shipmentPicks).toEqual({});
  });
});

describe('where a real order is picked', () => {
  const at = (kind: 'PICK' | 'STORAGE', levels: number[], n = 0) => SLOTS.filter((s) => s.kind === kind && levels.includes(s.level))[n].code;
  const stock = (...rows: [string, number][]) => r.wms.setState({ inventory: Object.fromEntries(rows.map(([locationCode, quantity]) => [locationCode, { locationCode, sku: SKU, quantity }])), boxAllocations: {} });
  const slot = (quantity = 5) => r.tasks.shipmentSlot(SKU, quantity).code;

  it('takes the pick shelves first, then levels 1–2, then the upper levels', () => {
    const [shelf, low, high] = [at('PICK', [1]), at('STORAGE', [2]), at('STORAGE', [4])];
    stock([high, 60], [low, 20], [shelf, 5]);
    expect(slot()).toBe(shelf);
    stock([high, 60], [low, 20], [shelf, 4]);
    expect(slot()).toBe(low);
    stock([high, 60], [low, 3], [shelf, 4]);
    expect(slot()).toBe(high);
  });

  it('prefers the fullest place and leaves promised boxes alone', () => {
    const [a, b] = [at('STORAGE', [1]), at('STORAGE', [1], 1)];
    stock([a, 20], [b, 40]);
    expect(slot()).toBe(b);
    wms().allocateBox('TR-0001-01', b, 20);
    wms().allocateBox('TR-0001-02', b, 20);
    expect(slot()).toBe(a);
  });

  it('always finds a place', () => {
    const [a, b] = [at('STORAGE', [1]), at('STORAGE', [4])];
    stock([a, 2], [b, 3]);
    expect(slot()).toBe(b);
    stock();
    expect(SLOT_BY_CODE.get(slot())?.kind).toBe('PICK');
  });

  const left = () => Object.fromEntries(Object.entries(wms().inventory).map(([code, x]) => [code, x.quantity]));
  const promise = (location: string, boxes: number) => {
    for (let i = 0; i < boxes; i += 1) wms().allocateBox(`TR-${location}-${i}`, location, 20);
  };
  const take = (quantity: number, locationCode = slot(quantity)) => {
    attach('PENDING');
    wms().reserveOrder('N');
    wms().apply({ type: 'PICK_CONFIRMED', orderNumber: L, locationCode, sku: SKU, quantity }, 'N');
    expect(wms().shipmentPicks[L]).toEqual({ [SKU]: quantity });
  };

  it('takes the rest from other places when the room is split, never a promised box', () => {
    const [a, b] = [at('STORAGE', [1]), at('STORAGE', [1], 1)];
    stock([a, 100], [b, 100]);
    promise(a, 4);
    promise(b, 4);
    take(30);
    expect(Object.values(left()).sort()).toEqual([80, 90]);
  });

  it('leaves boxes alone that were promised after the worker set off', () => {
    const [a, b] = [at('STORAGE', [1]), at('STORAGE', [1], 1)];
    stock([a, 40], [b, 20]);
    const planned = slot();
    expect(planned).toBe(a);
    promise(a, 2);
    take(5, planned);
    expect(left()).toEqual({ [a]: 40, [b]: 15 });
  });

  it('uses up loose units before it opens another box', () => {
    const [a, b, c] = [at('STORAGE', [1]), at('STORAGE', [1], 1), at('STORAGE', [1], 2)];
    stock([a, 60], [b, 39], [c, 40]);
    expect(slot()).toBe(b);
    take(21);
    expect(Object.values(left()).reduce((boxes, units) => boxes + Math.floor(units / 20), 0)).toBe(5); // 118 units
    expect(left()[b]).toBe(20);
  });

  it('takes only what is free when the racks on screen hold too few', () => {
    const a = at('STORAGE', [1]);
    stock([a, 45]);
    promise(a, 2);
    take(8);
    expect(left()).toEqual({ [a]: 40 });
  });
});
