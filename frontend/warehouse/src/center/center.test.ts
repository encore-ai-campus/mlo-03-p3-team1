import { describe, expect, it } from 'vitest';
import { getNavGrid } from '../game/navigation/navigation';
import { NpcManager } from '../game/npc/NpcManager';
import { buildNpcProfiles } from '../game/services';
import { PlayerWork, type WorkTarget } from '../game/work/PlayerWork';
import { zoneAt } from '../game/world/layout';
import { SLOT_BY_CODE } from '../game/world/racks';
import { LocalTaskSource } from '../mock/localTaskSource';
import { createLocalWms } from '../mock/localWms';
import { loadSeedDataset } from '../mock/seed';
import { LocalPlayerPort } from '../wms/playerPort';
import { CenterOperations, TRUCK_ARRIVE, TRUCK_LEAVE } from './CenterOperations';
import { findCenter, travelSeconds } from './centers';
import { LocalCenterLink, memoryStore, type KeyValueStore } from './link';
import { restoreCenter, saveCenter } from './persistence';

/** One shared clock and storage, like two tabs of one browser. */
function network() {
  const clock = { t: 1_000_000 };
  const now = () => clock.t;
  const storage = memoryStore();
  return { clock, now, storage, link: new LocalCenterLink(storage, now) };
}

function openCenter(net: { now: () => number; storage: KeyValueStore; link: LocalCenterLink; clock: { t: number } }, id: string, npcCount = 5) {
  const random = () => 0.42;
  const wms = createLocalWms(net.now, random);
  const dataset = loadSeedDataset();
  wms.getState().load(dataset, { connected: true });
  restoreCenter(net.storage, id, wms, net.link.list(), net.now());
  const tasks = new LocalTaskSource(wms, random);
  const nav = getNavGrid();
  const npcs = new NpcManager(buildNpcProfiles(dataset.npcs, npcCount, tasks, nav), nav, tasks, zoneAt, random);
  const work = new PlayerWork(wms, new LocalPlayerPort(wms, tasks, 'ME'), { actor: 'ME', onDuty: () => true, now: net.now, random });
  const news: string[] = [];
  const ops = new CenterOperations(findCenter(id)!, net.link, wms, { now: net.now, notify: (m) => news.push(m), save: () => saveCenter(net.storage, id, wms) });
  ops.tick();
  const units = (sku?: string) => Object.values(wms.getState().inventory).reduce((s, r) => s + (!sku || r.sku === sku ? r.quantity : 0), 0);
  /** Lets the crew work until `done` (or the time is up). */
  const run = (seconds: number, done: () => boolean = () => false) => {
    for (let i = 0; i < seconds * 10 && !done(); i += 1) {
      net.clock.t += 0.1;
      npcs.update(0.1, null);
      if (i % 5 === 0) ops.tick();
    }
    ops.tick();
  };
  return { wms, ops, work, units, run, news };
}

const SKU = 'COS-1001';
const status = (net: ReturnType<typeof network>, id: string) => net.link.list().find((t) => t.id === id)!.status;

describe('connected centers', () => {
  it('starts without any virtual work', () => {
    const c = openCenter(network(), 'DC-01');
    c.run(60);
    const s = c.wms.getState();
    expect(s.orders).toEqual([]);
    expect(s.asns).toEqual([]);
    expect(s.counters.receivedCartons + s.counters.pickedOrders + s.counters.packedOrders).toBe(0);
  });

  it('receives a supplier delivery: the truck arrives, is unloaded and leaves', () => {
    const net = network();
    const c = openCenter(net, 'DC-01');
    const before = c.units(SKU);
    const t = c.ops.requestInbound([{ sku: SKU, boxes: 3 }]);
    expect(c.wms.getState().reserveInboundCarton('ME', 'IN-01')).toBeNull(); // still on the road
    net.clock.t += travelSeconds(null, 'DC-01') + 1;
    c.ops.tick();
    expect(c.ops.trucks()[0]).toMatchObject({ dock: 'IN-01', direction: 'in', phase: 'arriving' });
    expect(c.wms.getState().reserveInboundCarton('ME', 'IN-01')).toBeNull(); // not at the dock yet
    net.clock.t += TRUCK_ARRIVE;
    c.ops.tick();
    expect(c.ops.trucks()[0].phase).toBe('docked');
    c.run(900, () => c.units(SKU) === before + 60);
    expect(c.units(SKU)).toBe(before + 60);
    expect(status(net, t.id)).toBe('COMPLETED');
    net.clock.t += TRUCK_LEAVE + 1;
    c.ops.tick();
    expect(c.ops.trucks()).toEqual([]);
  });

  it('moves stock from one center to another, box by box', () => {
    const net = network();
    const icheon = openCenter(net, 'DC-01');
    const daegu = openCenter(net, 'DC-04');
    const [from, to] = [icheon.units(SKU), daegu.units(SKU)];
    const result = icheon.ops.requestOutbound('DC-04', [{ sku: SKU, boxes: 2 }]);
    if ('refusal' in result) throw new Error(result.refusal);
    const id = result.transfer.id;
    expect(status(net, id)).toBe('RESERVED');
    icheon.run(1200, () => status(net, id) !== 'RESERVED');
    expect(status(net, id)).toBe('IN_TRANSIT');
    expect(icheon.units(SKU)).toBe(from - 40);
    expect(icheon.ops.trucks()[0]).toMatchObject({ direction: 'out', phase: 'leaving' });

    daegu.ops.tick();
    expect(daegu.ops.trucks()).toEqual([]);
    net.clock.t += travelSeconds('DC-01', 'DC-04') + 1;
    daegu.ops.tick();
    expect(status(net, id)).toBe('ARRIVED');
    daegu.run(1200, () => daegu.units(SKU) === to + 40);
    expect(daegu.units(SKU)).toBe(to + 40);
    expect(status(net, id)).toBe('COMPLETED');
  });

  it('refuses more boxes than the racks hold, counting open transfers', () => {
    const c = openCenter(network(), 'DC-01', 0);
    const free = c.ops.availableBoxes(SKU);
    expect(free).toBeGreaterThan(2);
    expect(c.ops.requestOutbound('DC-02', [{ sku: SKU, boxes: free + 1 }])).toHaveProperty('refusal');
    expect(c.ops.requestOutbound('DC-02', [{ sku: SKU, boxes: free }])).toHaveProperty('transfer');
    expect(c.ops.availableBoxes(SKU)).toBe(0);
    // Every promised box can really be picked, each from stock nobody else was promised.
    for (let i = 0; i < free; i += 1) {
      const order = c.wms.getState().reserveOrder('ME')!;
      expect(new LocalTaskSource(c.wms).allocateBox(order), order.orderNumber).not.toBeNull();
    }
  });

  it('gives the docks to the first trucks; the others wait', () => {
    const net = network();
    const c = openCenter(net, 'DC-01', 0);
    for (let i = 0; i < 4; i += 1) c.ops.requestOutbound('DC-02', [{ sku: SKU, boxes: 1 }]);
    expect(net.link.list().map((t) => t.outDock)).toEqual(['OUT-01', 'OUT-02', 'OUT-03', null]);
    expect(c.wms.getState().orders).toHaveLength(3);
    c.wms.getState().apply({ type: 'SHIPPING_COMPLETED', orderNumber: 'TR-0001-01', dock: 'OUT-01' }, 'ME');
    c.ops.tick();
    expect(net.link.list()[3].outDock).toBeNull(); // the first truck is still pulling out
    net.clock.t += TRUCK_LEAVE + 1;
    c.ops.tick();
    expect(net.link.list()[3].outDock).toBe('OUT-01');
  });

  it('lets the player pick a whole box from the rack; cancelling afterwards keeps the box moving', () => {
    const net = network();
    const c = openCenter(net, 'DC-01', 0);
    c.ops.requestOutbound('DC-04', [{ sku: SKU, boxes: 1 }]);
    const act = (t: WorkTarget) => {
      const o = c.work.interact(t);
      if (o.kind !== 'action') throw new Error(JSON.stringify(o));
      void o.finish();
      return o;
    };
    act({ kind: 'PICK_CART' });
    const before = c.units(SKU);
    const location = Object.values(c.wms.getState().boxAllocations)[0].location;
    expect(SLOT_BY_CODE.get(location)?.kind).toBe('STORAGE');
    const pick = act({ kind: 'RACK_BAY', locations: [location] });
    expect(pick.minigame).toMatchObject({ kind: 'pick', lines: [{ quantity: 1 }] });
    expect(c.units(SKU)).toBe(before - 20);
    c.work.cancel();
    expect(c.wms.getState().packQueue.map((e) => e.orderNumber)).toEqual(['TR-0001-01']);
  });

  it('keeps stock and half-done work over a reload', () => {
    const net = network();
    const first = openCenter(net, 'DC-01', 0);
    first.ops.requestOutbound('DC-04', [{ sku: SKU, boxes: 2 }]);
    const wms = first.wms.getState();
    const order = wms.reserveOrder('ME')!;
    const slot = new LocalTaskSource(first.wms).allocateBox(order)!;
    wms.apply({ type: 'PICK_CONFIRMED', orderNumber: order.orderNumber, locationCode: slot.code, sku: SKU, quantity: 20 }, 'ME');
    saveCenter(net.storage, 'DC-01', first.wms);

    const again = openCenter(net, 'DC-01', 5);
    expect(again.units(SKU)).toBe(first.units(SKU));
    expect(again.wms.getState().packQueue).toHaveLength(1);
    expect(again.wms.getState().orders).toHaveLength(2);
    again.run(1200, () => status(net, 'TR-0001') !== 'RESERVED');
    expect(status(net, 'TR-0001')).toBe('IN_TRANSIT');
    expect(again.units(SKU)).toBe(first.units(SKU) - 20);
  });

  it('ignores repeated reports of the same box', () => {
    const net = network();
    const t = net.link.create('DC-01', 'DC-02', [{ sku: SKU, boxes: 2 }]);
    net.link.loadBox(t.id, t.boxes[0].id);
    net.link.loadBox(t.id, t.boxes[0].id);
    net.link.unloadBox(t.id, t.boxes[0].id); // not even on the road
    expect(net.link.list()[0]).toMatchObject({ status: 'RESERVED', boxes: [{ loaded: true, unloaded: false }, { loaded: false }] });
  });

  it('parks the parcel truck at OUT-03 and keeps transfers off that dock', () => {
    const net = network();
    const c = openCenter(net, 'DC-01', 0);
    c.ops.setParcelTruck(true);
    c.ops.tick();
    expect(c.ops.parcelTruckReady()).toBe(false);
    expect(c.ops.trucks()).toMatchObject([{ dock: 'OUT-03', direction: 'out', transfer: null, phase: 'arriving' }]);
    expect(c.wms.getState().docks).toEqual({});
    net.clock.t += TRUCK_ARRIVE;
    c.ops.tick();
    expect(c.ops.parcelTruckReady()).toBe(true);
    expect(c.wms.getState().docks).toEqual({ 'OUT-03': 'PARCEL' });
    for (let i = 0; i < 3; i += 1) c.ops.requestOutbound('DC-02', [{ sku: SKU, boxes: 1 }]);
    expect(net.link.list().map((t) => t.outDock)).toEqual(['OUT-01', 'OUT-02', null]);

    c.ops.setParcelTruck(false);
    c.ops.tick();
    expect(c.ops.parcelTruckReady()).toBe(false);
    expect(c.wms.getState().docks).not.toHaveProperty('OUT-03');
    expect(c.ops.trucks().find((t) => !t.transfer)?.phase).toBe('leaving');
    expect(net.link.list()[2].outDock).toBeNull();
    net.clock.t += TRUCK_LEAVE;
    c.ops.tick();
    expect(net.link.list()[2].outDock).toBe('OUT-03');
  });

  it('lets a transfer leave OUT-03 before the parcel truck backs up', () => {
    const net = network();
    const c = openCenter(net, 'DC-01', 0);
    for (let i = 0; i < 3; i += 1) c.ops.requestOutbound('DC-02', [{ sku: SKU, boxes: 1 }]);
    net.clock.t += TRUCK_ARRIVE;
    c.ops.setParcelTruck(true);
    c.ops.tick();
    expect(c.ops.trucks().filter((t) => t.dock === 'OUT-03')).toMatchObject([{ transfer: { id: 'TR-0003' } }]);
    c.wms.getState().apply({ type: 'SHIPPING_COMPLETED', orderNumber: 'TR-0003-01', dock: 'OUT-03' }, 'ME');
    c.ops.tick();
    expect(c.ops.trucks().filter((t) => t.dock === 'OUT-03')).toMatchObject([{ phase: 'leaving' }]);
    net.clock.t += TRUCK_LEAVE;
    c.ops.tick();
    expect(c.ops.trucks().filter((t) => t.dock === 'OUT-03')).toMatchObject([{ transfer: null, phase: 'arriving' }]);
    net.clock.t += TRUCK_ARRIVE;
    c.ops.tick();
    expect(c.ops.parcelTruckReady()).toBe(true);
  });
});
