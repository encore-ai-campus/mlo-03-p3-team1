import { describe, expect, it } from 'vitest';
import { LocalTaskSource } from '../../mock/localTaskSource';
import { createLocalWms } from '../../mock/localWms';
import { loadSeedDataset } from '../../mock/seed';
import { isPromise, type Maybe } from '../../wms/maybe';
import { LocalPlayerPort } from '../../wms/playerPort';
import { INTERACTABLES, type InteractableKind } from '../world/layout';
import { SLOT_BY_CODE } from '../world/racks';
import { PlayerWork, type WorkEvent, type WorkResult, type WorkTarget } from './PlayerWork';

function setup() {
  let clock = 1000;
  let onDuty = true;
  const wms = createLocalWms(() => clock, () => 0.42);
  wms.getState().load(loadSeedDataset());
  const planner = new LocalTaskSource(wms, () => 0.42);
  const events: WorkEvent[] = [];
  const work = new PlayerWork(wms, new LocalPlayerPort(wms, planner, 'WORKER-001'), { actor: 'WORKER-001', onDuty: () => onDuty, now: () => clock, random: () => 0.3, onEvent: (e) => events.push(e) });
  return {
    wms,
    planner,
    work,
    events,
    advance: (seconds: number) => {
      clock += seconds;
    },
    setOnDuty: (value: boolean) => {
      onDuty = value;
    },
  };
}

/** The local simulation answers synchronously. */
function now(result: Maybe<WorkResult>): WorkResult {
  if (isPromise(result)) throw new Error('local work should not be async');
  return result;
}

function target(kind: InteractableKind, entityId?: string): WorkTarget {
  const def = INTERACTABLES.find((d) => d.kind === kind && (entityId === undefined || d.ref.entityId === entityId));
  if (!def) throw new Error(`no interactable ${kind} ${entityId ?? ''}`);
  return { kind, entityId: def.ref.entityId, locations: def.locations };
}

/** The rack bay / pick shelf bay that contains a location. */
function bayOf(code: string): WorkTarget {
  const def = INTERACTABLES.find((d) => (d.kind === 'RACK_BAY' || d.kind === 'PICK_BAY') && d.locations?.includes(code));
  if (!def) throw new Error(`no bay for ${code}`);
  return { kind: def.kind, entityId: def.ref.entityId, locations: def.locations };
}

/** Presses E and lets the timed action run to the end. */
function act(work: PlayerWork, t: WorkTarget): WorkResult {
  const outcome = work.interact(t);
  if (outcome.kind !== 'action') throw new Error(`expected an action at ${t.kind}, got ${JSON.stringify(outcome)}`);
  return now(outcome.finish());
}

/** The mini-game of the step at `t` (without playing it). */
function gameAt(work: PlayerWork, t: WorkTarget) {
  const outcome = work.interact(t);
  if (outcome.kind !== 'action') throw new Error(`expected an action at ${t.kind}`);
  return outcome.minigame ?? null;
}

/** Packs the two seeded picked totes, so a chute holds two parcels; returns its dock. */
function chuteWithTwoParcels(wms: ReturnType<typeof setup>['wms'], advance: (s: number) => void): string {
  for (const e of wms.getState().packQueue.slice(0, 2)) {
    wms.getState().apply({ type: 'PACK_TOTE_TAKEN', orderNumber: e.orderNumber }, 'TEST');
    wms.getState().apply({ type: 'PACKING_COMPLETED', orderNumber: e.orderNumber, station: 'PACK-01' }, 'TEST');
  }
  advance(300);
  const byDock = new Map<string, number>();
  for (const e of wms.getState().shipQueue.filter((x) => !x.taken && !x.reservedBy)) byDock.set(e.dock!, (byDock.get(e.dock!) ?? 0) + 1);
  const dock = [...byDock.entries()].find(([, n]) => n >= 2)?.[0];
  if (!dock) throw new Error('no chute with two parcels');
  return dock;
}

const totalUnits = (wms: ReturnType<typeof setup>['wms']) => Object.values(wms.getState().inventory).reduce((s, r) => s + r.quantity, 0);

describe('PlayerWork', () => {
  it('needs a check-in before taking work', () => {
    const { work, setOnDuty } = setup();
    setOnDuty(false);
    const outcome = work.interact(target('PICK_CART'));
    expect(outcome.kind).toBe('message');
    expect(work.jobType).toBeNull();
  });

  it('receives an inbound carton: dock scan → table inspection → conveyor', () => {
    const { wms, work } = setup();
    act(work, target('INBOUND_DOCK', 'IN-02'));
    expect(work.jobType).toBe('INBOUND_RECEIVE');
    expect(work.carry).toBe('box');
    const reservation = wms.getState().inboundReservations.find((r) => r.reservedBy === 'WORKER-001');
    expect(reservation?.dock).toBe('IN-02');

    // The conveyor refuses an uninspected carton.
    expect(work.interact(target('INBOUND_CONVEYOR')).kind).toBe('message');
    act(work, target('WORK_TABLE', 'RECV-02'));
    const result = act(work, target('INBOUND_CONVEYOR'));

    expect(result.completed).toBe('INBOUND_RECEIVE');
    expect(work.jobType).toBeNull();
    expect(work.carry).toBeNull();
    const s = wms.getState();
    expect(s.counters.receivedCartons).toBe(1);
    expect(s.counters.receivedUnits).toBe(reservation!.quantity);
    expect(s.inboundReservations).toHaveLength(0);
    expect(s.putawayQueue.some((c) => c.id === reservation!.cartonId)).toBe(true);
  });

  it('puts a carton away only at the directed location', () => {
    const { wms, work } = setup();
    act(work, target('PUTAWAY_STAGE'));
    expect(work.jobType).toBe('PUTAWAY');
    const view = work.view()!;
    const location = view.target!.label;
    const slot = SLOT_BY_CODE.get(location)!;
    expect(slot.kind).toBe('STORAGE');
    expect(slot.level).toBeLessThanOrEqual(2);
    const carton = wms.getState().putawayQueue.find((c) => c.reservedBy === 'WORKER-001')!;
    expect(carton.takenAt).not.toBeNull();

    // Another bay: location mismatch.
    const other = INTERACTABLES.find((d) => d.kind === 'RACK_BAY' && !d.locations?.includes(location))!;
    expect(work.interact({ kind: 'RACK_BAY', entityId: other.ref.entityId, locations: other.locations }).kind).toBe('message');

    const before = wms.getState().inventory[location]?.quantity ?? 0;
    const unitsBefore = totalUnits(wms);
    const result = act(work, bayOf(location));
    expect(result.completed).toBe('PUTAWAY');
    const s = wms.getState();
    expect(s.inventory[location].quantity).toBe(before + carton.quantity);
    expect(s.inventory[location].sku).toBe(carton.sku);
    expect(totalUnits(wms)).toBe(unitsBefore + carton.quantity);
    expect(s.putawayQueue.some((c) => c.id === carton.id)).toBe(false);
  });

  it('picks an order, packs a tote and ships the parcel', () => {
    const { wms, work, advance } = setup();
    const unitsBefore = totalUnits(wms);

    act(work, target('PICK_CART'));
    expect(work.jobType).toBe('PICKING');
    expect(work.carry).toBe('cart');
    const orderNumber = work.view()!.title.split(' ')[0];
    const lines = work.view()!.steps.length - 2;
    expect(lines).toBeGreaterThan(0);
    // PACK-IN refuses an unfinished pick.
    expect(work.interact(target('PACK_IN')).kind).toBe('message');

    for (let i = 0; i < 10 && work.view()!.target!.label !== 'PACK-IN'; i += 1) act(work, bayOf(work.view()!.target!.label));
    expect(work.view()!.steps.slice(1, -1).every((s) => s.done)).toBe(true);
    const picked = unitsBefore - totalUnits(wms);
    expect(picked).toBeGreaterThan(0);
    expect(wms.getState().counters.pickedUnits).toBe(picked);

    expect(act(work, target('PACK_IN')).completed).toBe('PICKING');
    expect(wms.getState().orderStatus[orderNumber]).toBe('PICKED');
    expect(wms.getState().packQueue.some((e) => e.orderNumber === orderNumber)).toBe(true);

    // Packing: take a tote at PACK-IN, inspect at a station, then pack at the same station.
    act(work, target('PACK_IN'));
    expect(work.jobType).toBe('PACKING');
    expect(work.carry).toBe('tote');
    const packOrder = work.view()!.title.split(' ')[0];
    act(work, target('PACKING_STATION', 'PACK-03'));
    expect(work.interact(target('PACKING_STATION', 'PACK-04')).kind).toBe('message');
    expect(act(work, target('PACKING_STATION', 'PACK-03')).completed).toBe('PACKING');
    expect(wms.getState().orderStatus[packOrder]).toBe('PACKED');
    const dock = wms.getState().shipQueue.find((e) => e.orderNumber === packOrder)!.dock!;

    // Shipping: once the parcel reached its chute, carry it to the same dock.
    advance(120);
    act(work, target('SHIPPING_DOCK', dock));
    expect(work.jobType).toBe('SHIPPING');
    const shipOrder = work.view()!.title.split(' ')[0];
    const wrongDock = ['OUT-01', 'OUT-02', 'OUT-03'].find((d) => d !== dock)!;
    expect(work.interact(target('OUTBOUND_DOCK', wrongDock)).kind).toBe('message');
    expect(act(work, target('OUTBOUND_DOCK', dock)).completed).toBe('SHIPPING');
    const s = wms.getState();
    expect(s.orderStatus[shipOrder]).toBe('SHIPPED');
    expect(s.counters.shippedOrders).toBe(1);
    expect(s.shippedByDock[dock]).toBe(1);
    expect(work.completed).toBe(3);
  });

  it('refuses new work while the hands are full', () => {
    const { work } = setup();
    act(work, target('INBOUND_DOCK', 'IN-01'));
    expect(work.interact(target('PICK_CART')).kind).toBe('message');
    expect(work.interact(target('PUTAWAY_STAGE')).kind).toBe('message');
    expect(work.jobType).toBe('INBOUND_RECEIVE');
  });

  it('holds its reservation: NPCs cannot take the same carton', () => {
    const { wms, work } = setup();
    act(work, target('PUTAWAY_STAGE'));
    const mine = wms.getState().putawayQueue.find((c) => c.reservedBy === 'WORKER-001')!;
    const npc = wms.getState().reservePutawayCarton('NPC-002');
    expect(npc?.id).not.toBe(mine.id);
  });

  it('an action cut short by a cancel applies nothing', () => {
    const { wms, work } = setup();
    act(work, target('INBOUND_DOCK', 'IN-02'));
    act(work, target('WORK_TABLE', 'RECV-02'));
    const pending = work.interact(target('INBOUND_CONVEYOR'));
    expect(pending.kind).toBe('action');
    work.cancel();
    const result = pending.kind === 'action' ? now(pending.finish()) : null;
    expect(result?.tone).toBe('warn');
    expect(result?.completed).toBeUndefined();
    expect(wms.getState().counters.receivedCartons).toBe(0);
    expect(wms.getState().inboundReservations).toHaveLength(0);
    expect(work.carry).toBeNull();
  });

  it('cancelling gives the work back to the queues', () => {
    const { wms, work, advance } = setup();

    act(work, target('PUTAWAY_STAGE'));
    const carton = wms.getState().putawayQueue.find((c) => c.reservedBy === 'WORKER-001')!;
    expect(work.cancel()).toContain('반납');
    const back = wms.getState().putawayQueue.find((c) => c.id === carton.id)!;
    expect(back.reservedBy).toBeNull();
    expect(back.takenAt).toBeNull();
    expect(work.jobType).toBeNull();

    act(work, target('PACK_IN'));
    const tote = work.view()!.title.split(' ')[0];
    work.cancel();
    expect(wms.getState().packQueue.find((e) => e.orderNumber === tote)).toMatchObject({ taken: false, reservedBy: null });
    expect(wms.getState().orderStatus[tote]).toBe('PICKED');

    advance(1);
    const parcel = wms.getState().shipQueue.find((e) => !e.taken)!;
    act(work, target('SHIPPING_DOCK', parcel.dock));
    work.cancel();
    expect(wms.getState().shipQueue.find((e) => e.orderNumber === parcel.orderNumber)).toMatchObject({ taken: false, reservedBy: null });
  });

  it('every skill step comes with its mini-game, built from the job', () => {
    const { wms, work, advance } = setup();
    const dock = gameAt(work, target('INBOUND_DOCK', 'IN-01'));
    expect(dock).toMatchObject({ kind: 'scan', variant: 'barcode' });
    act(work, target('INBOUND_DOCK', 'IN-01'));
    const carton = wms.getState().inboundReservations.find((r) => r.reservedBy === 'WORKER-001')!;
    expect(gameAt(work, target('WORK_TABLE', 'RECV-01'))).toMatchObject({ kind: 'count', quantity: carton.quantity, product: { sku: carton.sku } });
    act(work, target('WORK_TABLE', 'RECV-01'));
    expect(gameAt(work, target('INBOUND_CONVEYOR'))).toMatchObject({ kind: 'conveyor', product: { sku: carton.sku } });
    act(work, target('INBOUND_CONVEYOR'));

    act(work, target('PUTAWAY_STAGE'));
    const location = work.view()!.target!.label;
    const slot = gameAt(work, bayOf(location));
    expect(slot).toMatchObject({ kind: 'slot', location, level: SLOT_BY_CODE.get(location)!.level });
    expect(slot?.kind === 'slot' && slot.weightKg).toBeGreaterThan(0.5);
    act(work, bayOf(location));

    act(work, target('PICK_CART'));
    const pickAt = work.view()!.target!.label;
    const pick = gameAt(work, bayOf(pickAt));
    expect(pick?.kind).toBe('pick');
    expect(pick?.kind === 'pick' && pick.lines[0].location).toBe(pickAt);
    work.cancel();

    act(work, target('PACK_IN'));
    const order = work.view()!.title.split(' ')[0];
    expect(gameAt(work, target('PACKING_STATION', 'PACK-01'))).toMatchObject({ kind: 'box', orderNumber: order });
    act(work, target('PACKING_STATION', 'PACK-01'));
    expect(gameAt(work, target('PACKING_STATION', 'PACK-01'))).toMatchObject({ kind: 'tape', orderNumber: order });
    act(work, target('PACKING_STATION', 'PACK-01'));

    advance(1);
    const parcel = wms.getState().shipQueue.find((e) => !e.taken)!;
    act(work, target('SHIPPING_DOCK', parcel.dock));
    const scan = gameAt(work, target('OUTBOUND_DOCK', parcel.dock));
    expect(scan).toMatchObject({ kind: 'scan', variant: 'qr' });
    expect(scan?.kind === 'scan' && scan.labels).toHaveLength(1);
  });

  it('reports what happens to the work for the score', () => {
    const { work, events } = setup();
    act(work, target('PUTAWAY_STAGE'));
    const location = work.view()!.target!.label;
    const other = INTERACTABLES.find((d) => d.kind === 'RACK_BAY' && !d.locations?.includes(location))!;
    work.interact({ kind: 'RACK_BAY', entityId: other.ref.entityId, locations: other.locations });
    act(work, bayOf(location));
    expect(events).toEqual([
      { type: 'started', job: 'PUTAWAY' },
      { type: 'mistake', code: 'WRONG_LOCATION' },
      { type: 'finished', job: 'PUTAWAY', size: {}, title: `${location} 적치` },
    ]);
    act(work, target('PICK_CART'));
    work.cancel();
    expect(events.at(-1)).toEqual({ type: 'cancelled', job: 'PICKING' });
    // A heavy carton is a load for the balance game; the pick cart is not.
    expect(work.load()).toBeNull();
    act(work, target('PUTAWAY_STAGE'));
    expect(work.load()).toMatchObject({ count: 1 });
    expect(work.load()!.weightKg).toBeGreaterThan(0.5);
  });

  it('stacks parcels of the same dock and loads them in one trip', () => {
    const { wms, work, advance } = setup();
    const dock = chuteWithTwoParcels(wms, advance);

    act(work, target('SHIPPING_DOCK', dock));
    const one = work.load()!;
    expect(work.interact(target('SHIPPING_DOCK', dock)).kind).toBe('action');
    act(work, target('SHIPPING_DOCK', dock));
    const two = work.load()!;
    expect(two.count).toBe(2);
    expect(two.weightKg).toBeGreaterThan(one.weightKg);
    // Another dock's chute cannot add to the stack.
    const otherDock = ['OUT-01', 'OUT-02', 'OUT-03'].find((d) => d !== dock)!;
    expect(work.interact(target('SHIPPING_DOCK', otherDock)).kind).not.toBe('action');

    const scan = gameAt(work, target('OUTBOUND_DOCK', dock));
    expect(scan?.kind === 'scan' && scan.labels).toHaveLength(2);
    const result = act(work, target('OUTBOUND_DOCK', dock));
    expect(result.completed).toBe('SHIPPING');
    expect(result.xp).toBe(200);
    expect(work.completed).toBe(2);
    expect(wms.getState().shippedByDock[dock]).toBe(2);
    expect(work.jobType).toBeNull();
  });

  it('cancelling a stack gives every parcel back', () => {
    const { wms, work, advance } = setup();
    const dock = chuteWithTwoParcels(wms, advance);
    act(work, target('SHIPPING_DOCK', dock));
    act(work, target('SHIPPING_DOCK', dock));
    expect(work.cancel()).toContain('2개');
    expect(wms.getState().shipQueue.filter((e) => e.reservedBy === 'WORKER-001' || e.taken)).toHaveLength(0);
  });
});
