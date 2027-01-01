import { beforeEach, describe, expect, it } from 'vitest';
import { getNavGrid } from '../game/navigation/navigation';
import { NpcManager } from '../game/npc/NpcManager';
import { buildNpcProfiles } from '../game/services';
import { zoneAt } from '../game/world/layout';
import { LocalTaskSource } from '../mock/localTaskSource';
import { createLocalWms } from '../mock/localWms';
import { loadSeedDataset } from '../mock/seed';
import { FakeShipments } from './fakeShipments';
import { LedgerError, type LedgerLine, type ShipmentApi, type ShipmentStatus } from './ledgerApi';
import { LiveOrders } from './liveOrders';

const ALL = ['PICKING_STARTED', 'PICKING_COMPLETED', 'PACKING_STARTED', 'PACKING_COMPLETED', 'SHIPPING_COMPLETED'];
const ITEMS = [
  { sku: 'COS-1001', name: '크림', quantity: 2, lotCode: 'L-1', expiresOn: '2027-08-31' },
  { sku: 'COS-1002', name: '로션', quantity: 1, lotCode: null, expiresOn: null },
];
const lost = () => new LedgerError('재고 서버에 연결하지 못했어요.', true);

function world({ npcs: npcCount = 6, wait = 0, api }: { npcs?: number; wait?: number; api?: (server: FakeShipments) => ShipmentApi } = {}) {
  const clock = { t: 1_000_000 };
  const now = () => clock.t;
  const random = () => 0.42;
  const wms = createLocalWms(now, random);
  const dataset = loadSeedDataset();
  wms.getState().load(dataset, { connected: true });
  const tasks = new LocalTaskSource(wms, random);
  const nav = getNavGrid();
  const npcs = new NpcManager(buildNpcProfiles(dataset.npcs, npcCount, tasks, nav), nav, tasks, zoneAt, random);
  const server = new FakeShipments(now, wait);
  const w = { signedIn: true, truck: false, ready: true, visible: true, asked: [] as number[] };
  const shipped: LedgerLine[][] = [];
  const shown: string[] = [];
  const news: string[] = [];
  const live = new LiveOrders('DC-01', api?.(server) ?? server, wms, {
    show: (sku) => shown.push(sku),
    shipped: (lines) => shipped.push(lines),
    setParcelTruck: (wanted) => {
      w.truck = wanted;
      wms.getState().setDocks(wanted ? { 'OUT-03': 'PARCEL' } : {});
    },
    parcelTruckReady: () => w.truck && w.ready,
    signedIn: () => w.signedIn,
    visible: () => w.visible,
    checkLogin: () => w.asked.push(clock.t),
    notify: (message) => news.push(message),
  }, now);
  const run = async (seconds: number, done: () => boolean = () => false) => {
    for (let i = 0; i < seconds * 10 && !done(); i += 1) {
      clock.t = Math.round(clock.t * 10 + 1) / 10; // stays exact at the ticks
      if (w.visible) npcs.update(0.1, null); // a hidden tab draws no frames
      if (i % 5 === 4) await live.tick();
    }
    return done();
  };
  const state = () => live.store.getState();
  const floor = () => Object.entries(wms.getState().orderStatus);
  return Object.assign(w, { clock, wms, npcs, server, live, shipped, shown, news, run, state, floor });
}

let w: ReturnType<typeof world>;
let id: number;
beforeEach(() => {
  w = world();
  id = w.server.add(2256327, ITEMS).id;
});
/** The server makes the change, but its answer gets lost once. */
function loseAnswerOnce(call: string) {
  w.server.after = (c) => {
    if (c !== call) return;
    w.server.after = () => {};
    throw lost();
  };
}
const writes = () => w.server.calls.filter((c) => c !== 'list' && c !== 'settings');
const reset = (options: Parameters<typeof world>[0], status: ShipmentStatus = 'REQUESTED') => {
  w = world(options);
  id = w.server.add(2256327, ITEMS, status).id;
};

describe('real orders', () => {
  it('sends nothing until it is started', async () => {
    await w.run(120);
    expect(w.server.calls).toEqual([]);
    expect(w.truck).toBe(false);
  });

  it('ships a real order with the crew, one step at a time', async () => {
    const began = w.clock.t;
    w.live.start();
    expect(await w.run(900, () => w.server.status(id) === 'SHIPPED')).toBe(true);
    console.info(`[measure] one order: ${Math.round(w.clock.t - began)}s`);
    expect(w.server.recorded).toEqual(ALL);
    await w.run(1);
    expect(w.state()).toMatchObject({ on: true, current: null, confirming: false });
    expect(w.shipped).toEqual([[{ sku: 'COS-1001', quantity: 2 }, { sku: 'COS-1002', quantity: 1 }]]);
    expect(w.shown).toEqual(['COS-1001', 'COS-1002']);
    expect(w.floor()).toEqual([]);
    expect(w.news).toEqual(['주문 2256327 출고를 마쳤어요.']);
  });

  it('puts the order on the floor with its lots only after picking was started on the server', async () => {
    w.live.start();
    await w.run(60, () => w.state().current !== null);
    expect(w.state().current).toMatchObject({ orderNumber: null, shipment: { orderId: 2256327 } });
    expect(w.floor()).toEqual([]);
    await w.run(60, () => w.floor().length > 0);
    expect(w.server.recorded).toEqual(['PICKING_STARTED']);
    expect(w.wms.getState().orders[0]).toMatchObject({
      orderNumber: 'ORD-2256327',
      shipment: { id, dock: 'OUT-03' },
      items: [{ sku: 'COS-1001', quantity: 2, lot: { code: 'L-1', expiresOn: '2027-08-31' } }, { sku: 'COS-1002', quantity: 1 }],
    });
  });

  it('confirms a shipped order whose answer was lost, without taking another one', async () => {
    w.server.add(2, ITEMS);
    loseAnswerOnce('SHIPPING_COMPLETED');
    w.live.start();
    expect(await w.run(900, () => w.shipped.length === 1)).toBe(true);
    const sent = writes().slice(writes().indexOf('SHIPPING_COMPLETED'));
    expect(sent.slice(0, 2)).toEqual(['SHIPPING_COMPLETED', 'SHIPPING_COMPLETED']);
    expect(w.server.recorded).toEqual(ALL);
  });

  it('takes no step twice when every answer is lost once', async () => {
    for (const event of ['claim', ...ALL]) {
      reset({});
      loseAnswerOnce(event);
      w.live.start();
      expect(await w.run(900, () => w.shipped.length === 1), event).toBe(true);
      expect(w.server.recorded, event).toEqual(ALL);
    }
  });

  it('does not start picking when stopped right after the claim', async () => {
    w.live.start();
    await w.run(60, () => w.state().current !== null);
    w.live.stop();
    await w.run(5);
    expect(w.server.recorded).toEqual([]);
    expect(w.state()).toMatchObject({ on: false, stopping: false, current: null });
    expect(w.truck).toBe(false);
  });

  it('does not start picking when stopped while the start never reached the server', async () => {
    let failures = 0;
    w.server.before = (call) => {
      if (call !== 'PICKING_STARTED') return;
      failures += 1;
      throw lost();
    };
    w.live.start();
    await w.run(60, () => failures === 2);
    w.live.stop();
    w.server.before = () => {};
    expect(await w.run(60, () => !w.state().on)).toBe(true);
    await w.run(60);
    expect(w.server.recorded).toEqual([]);
    expect(w.server.status(id)).toBe('REQUESTED');
    expect(w.floor()).toEqual([]);
  });

  it('finishes the order when stopped while only the answer of the start was lost', async () => {
    loseAnswerOnce('PICKING_STARTED');
    w.live.start();
    await w.run(60, () => w.server.status(id) === 'PICKING');
    w.live.stop();
    expect(await w.run(900, () => !w.state().on)).toBe(true);
    expect(w.server.recorded).toEqual(ALL);
  });

  it('takes no order whose claim is answered after stop', async () => {
    let answer = () => {};
    reset(
      {
        api: (server) => ({
          shipments: (c) => server.shipments(c),
          shipmentSettings: () => server.shipmentSettings(),
          recordShipment: (i, e) => server.recordShipment(i, e),
          claimShipment: async (c) => {
            await new Promise<void>((r) => (answer = r));
            return server.claimShipment(c);
          },
        }),
      },
      'PICKED',
    );
    w.live.start();
    for (let i = 0; i < 4; i += 1) void (await Promise.race([w.live.tick(), new Promise((r) => setTimeout(r, 5))]));
    w.live.stop();
    answer();
    await new Promise((r) => setTimeout(r, 5));
    expect(await w.run(60, () => !w.state().on)).toBe(true);
    expect(w.server.calls.filter((c) => c !== 'list' && c !== 'settings')).toEqual(['claim']);
    expect(w.floor()).toEqual([]);
  });

  it('tells that an order taken before stop stays held for a while', async () => {
    w.live.start();
    await w.run(60, () => w.state().current !== null);
    w.live.stop();
    await w.run(1);
    expect(w.state()).toMatchObject({ on: false, notice: expect.stringContaining('최대 2분') });
    w.live.start();
    await w.run(1);
    expect(w.state().notice).toBeNull();
  });

  it('takes no other order while it checks after stop whether picking was started', async () => {
    w.server.before = (call) => {
      if (call === 'PICKING_STARTED') throw lost();
    };
    w.live.start();
    await w.run(60, () => w.server.calls.includes('PICKING_STARTED'));
    w.live.stop();
    const claims = writes().filter((c) => c === 'claim').length;
    expect(await w.run(60, () => !w.state().on)).toBe(true);
    expect(writes().filter((c) => c === 'claim')).toHaveLength(claims);
    expect(w.state().notice).toContain('최대 2분');
  });

  it('takes no order and starts no picking in a hidden tab', async () => {
    w.visible = false;
    w.live.start();
    await w.run(60);
    expect(writes()).toEqual([]);
    w.visible = true;
    await w.run(60, () => w.state().current !== null);
    w.visible = false;
    await w.run(60);
    expect(writes()).toEqual(['claim']);
    expect(w.server.status(id)).toBe('REQUESTED');
    w.visible = true;
    expect(await w.run(900, () => w.shipped.length === 1)).toBe(true);
    expect(writes().slice(0, 3)).toEqual(['claim', 'claim', 'PICKING_STARTED']); // still ours?
    expect(w.server.recorded).toEqual(ALL);
  });

  it('confirms a start that was sent before the tab was hidden', async () => {
    loseAnswerOnce('PICKING_STARTED');
    w.live.start();
    await w.run(60, () => w.server.status(id) === 'PICKING');
    w.visible = false;
    await w.run(10);
    expect(writes()).toEqual(['claim', 'PICKING_STARTED', 'PICKING_STARTED']);
    expect(w.state().current?.shipment.status).toBe('PICKING');
  });

  it.each([11, 14])('goes on when the list takes %i seconds every time', async (seconds) => {
    reset({
      api: (server) => ({
        shipments: async (c) => {
          w.clock.t += seconds;
          return server.shipments(c);
        },
        shipmentSettings: () => server.shipmentSettings(),
        claimShipment: (c) => server.claimShipment(c),
        recordShipment: (i, e) => server.recordShipment(i, e),
      }),
    });
    w.live.start();
    expect(await w.run(60, () => w.server.status(id) === 'PICKING')).toBe(true);
  });

  it('repeats a failed step after 2, 4, 8, 16, 30, 30 seconds; the next step stays closed', async () => {
    w.live.start();
    const times: number[] = [];
    w.server.before = (call) => {
      if (call !== 'PICKING_COMPLETED') return;
      times.push(w.clock.t);
      throw lost();
    };
    expect(await w.run(600, () => times.length === 7)).toBe(true);
    expect(times.slice(1).map((t, i) => Math.round((t - times[i]) * 2) / 2)).toEqual([2, 4, 8, 16, 30, 30]);
    expect(writes().slice(-7)).toEqual(Array(7).fill('PICKING_COMPLETED')); // no claim in between
    expect(w.wms.getState().reservePackTote('N')).toBeNull();
    expect(w.state()).toMatchObject({ confirming: true, notice: '서버 응답을 기다리고 있어요.' });
  });

  it('goes on after a short outage', async () => {
    w.live.start();
    let failures = 0;
    w.server.before = (call) => {
      if (call === 'PICKING_COMPLETED' && (failures += 1) <= 3) throw lost();
    };
    expect(await w.run(900, () => w.shipped.length === 1)).toBe(true);
    expect(w.server.recorded).toEqual(ALL);
    await w.run(1);
    expect(w.state().notice).toBeNull();
  });

  it('goes on with the next order when the customer cancelled before picking', async () => {
    const next = w.server.add(2, ITEMS).id;
    w.live.start();
    await w.run(60, () => w.state().current !== null);
    w.server.cancel(id);
    expect(await w.run(900, () => w.server.status(next) === 'SHIPPED')).toBe(true);
    expect(w.news[0]).toBe('주문 2256327 · 취소된 주문이에요.');
    expect(w.server.status(id)).toBe('CANCELED');
    expect(w.shipped).toHaveLength(1);
  });

  it.each([
    ['PICKING', 1],
    ['PICKED', 2],
    ['PACKING', 3],
    ['PACKED', 4],
  ] as const)('takes up an order at %s and records only the steps that are left', async (status, done) => {
    reset({});
    await w.server.claimShipment('DC-01'); // held since before the reload
    for (const event of ALL.slice(0, done)) await w.server.recordShipment(id, event as never);
    expect(w.server.status(id)).toBe(status);
    w.live.start();
    expect(await w.run(900, () => w.shipped.length === 1)).toBe(true);
    expect(w.server.status(id)).toBe('SHIPPED');
    expect(w.server.recorded).toEqual(ALL);
    expect(w.server.calls.filter((c) => ALL.includes(c))).toEqual(ALL);
  });

  it('lets go of an order whose time ran out while it was packed, and goes on with the next', async () => {
    const next = w.server.add(2, ITEMS).id;
    w.live.start();
    expect(await w.run(900, () => w.server.status(id) === 'PACKING')).toBe(true);
    w.server.expire(id);
    expect(await w.run(900, () => w.server.status(next) === 'SHIPPED')).toBe(true);
    expect(w.server.status(id)).toBe('PACKING'); // the automatic worker goes on with it
    expect(w.news[0]).toBe('주문 2256327 · 맡은 시간이 지나 자동 작업자가 이어받아요.');
    await w.run(2);
    expect(w.floor()).toEqual([]);
  });

  it('goes on with an order it can take again after its time ran out', async () => {
    w.live.start();
    expect(await w.run(900, () => w.state().current?.shipment.status === 'PICKED')).toBe(true);
    w.server.expire(id);
    expect(await w.run(900, () => w.shipped.length === 1)).toBe(true);
    expect(w.server.recorded).toEqual(ALL);
    expect(w.news).toEqual(['주문 2256327 출고를 마쳤어요.']);
  });

  it('starts again from the step the server is at when that is further than the screen', async () => {
    w.live.start();
    await w.run(60, () => w.floor().length > 0);
    await w.server.recordShipment(id, 'PICKING_COMPLETED'); // the same admin in another browser
    expect(await w.run(40, () => w.floor().some(([n]) => n === 'ORD-2256327-2'))).toBe(true);
    expect(w.floor()).toHaveLength(1);
    expect(await w.run(900, () => w.shipped.length === 1)).toBe(true);
    expect(w.server.recorded).toEqual(ALL);
  });

  it('does not disturb a packer when the tote went back to PACK-IN', async () => {
    reset({ npcs: 0 }, 'PICKED');
    w.live.start();
    await w.run(60, () => w.floor().length > 0);
    const wms = w.wms.getState();
    wms.reservePackTote('N');
    wms.apply({ type: 'PACK_TOTE_TAKEN', orderNumber: 'ORD-2256327' }, 'N');
    expect(await w.run(5, () => w.server.status(id) === 'PACKING')).toBe(true);
    wms.returnPackTote('ORD-2256327');
    await w.run(70);
    expect(w.floor()).toEqual([['ORD-2256327', 'PICKED']]);
    expect(w.wms.getState().reservePackTote('N')).not.toBeNull();
  });

  it('keeps the order while work goes on, and gives it up after ten minutes without progress', async () => {
    reset({ npcs: 0 });
    w.live.start();
    expect(await w.run(300)).toBe(false);
    expect(await w.server.claimShipment('DC-01')).toMatchObject({ id }); // extended all the time
    expect(await w.run(400, () => !w.state().on)).toBe(true);
    expect(w.state()).toMatchObject({ current: null, notice: expect.stringContaining('10분') });
    expect(w.floor()).toEqual([]);
    const calls = w.server.calls.length;
    await w.run(120);
    expect(w.server.calls).toHaveLength(calls);
  });

  it('asks nothing while nobody is signed in and looks after the order once somebody is', async () => {
    w.live.start();
    expect(await w.run(900, () => w.wms.getState().orderStatus['ORD-2256327'] === 'PICKED')).toBe(true);
    w.signedIn = false;
    const calls = w.server.calls.length;
    await w.run(900); // longer than the ten minutes, too
    expect(w.server.calls).toHaveLength(calls);
    w.signedIn = true;
    w.server.expire(id); // the automatic worker has it by now
    expect(await w.run(5, () => w.state().current === null)).toBe(true);
    expect(w.state().on).toBe(true);
    expect(writes().slice(-2)).toEqual(['PICKING_COMPLETED', 'claim']);
  });

  it('has the login checked again every ten seconds while it runs, so a short outage needs nobody', async () => {
    w.signedIn = false;
    await w.run(30);
    expect(w.asked).toEqual([]);
    w.live.start();
    const began = w.clock.t;
    await w.run(31);
    expect(w.asked.map((t) => Math.round(t - began))).toEqual([11, 21, 31]);
    w.signedIn = true;
    await w.run(30);
    expect(w.asked).toHaveLength(3);
  });

  it('sends the step that was refused for the login first, before any claim', async () => {
    w.live.start();
    w.server.before = (call) => {
      if (call !== 'PACKING_COMPLETED' || !w.signedIn) return;
      w.signedIn = false;
      throw new LedgerError('로그인이 만료됐어요.', false);
    };
    expect(await w.run(900, () => !w.signedIn)).toBe(true);
    await w.run(60);
    const sent = writes().length;
    w.server.before = () => {};
    w.signedIn = true;
    expect(await w.run(900, () => w.shipped.length === 1)).toBe(true);
    expect(writes()[sent]).toBe('PACKING_COMPLETED');
    expect(w.server.recorded).toEqual(ALL);
  });

  it('finishes only the order in progress when stopped', async () => {
    const next = w.server.add(2, ITEMS).id;
    w.live.start();
    await w.run(60, () => w.floor().length > 0);
    w.live.stop();
    expect(w.state()).toMatchObject({ on: true, stopping: true });
    expect(await w.run(900, () => !w.state().on)).toBe(true);
    expect([w.server.status(id), w.server.status(next)]).toEqual(['SHIPPED', 'REQUESTED']);
    await w.run(1);
    expect(w.truck).toBe(false);
    const calls = w.server.calls.length;
    await w.run(60);
    expect(w.server.calls).toHaveLength(calls);
  });

  it('goes on when stopping is taken back', async () => {
    const next = w.server.add(2, ITEMS).id;
    w.live.start();
    await w.run(60, () => w.floor().length > 0);
    w.live.stop();
    w.live.start();
    expect(w.state().stopping).toBe(false);
    expect(await w.run(1800, () => w.server.status(next) === 'SHIPPED')).toBe(true);
  });

  it('has one request on its way at most, however late the answers are', async () => {
    let open = 0;
    let most = 0;
    const pending: (() => void)[] = [];
    reset({
      api: (server) =>
        new Proxy(server, {
          get(target, key) {
            const value = Reflect.get(target, key) as unknown;
            if (typeof value !== 'function') return value;
            return async (...args: unknown[]) => {
              most = Math.max(most, (open += 1));
              await new Promise<void>((r) => pending.push(r));
              open -= 1;
              return (value as (...a: unknown[]) => unknown).apply(target, args);
            };
          },
        }),
    });
    w.live.start();
    for (let i = 0; i < 1800 && w.shipped.length === 0; i += 1) {
      for (let k = 0; k < 5; k += 1) {
        w.clock.t += 0.1;
        w.npcs.update(0.1, null);
      }
      void w.live.tick();
      if (i % 4 === 3) pending.shift()?.();
      await new Promise((r) => setTimeout(r, 0));
    }
    expect(w.shipped).toHaveLength(1);
    expect(most).toBe(1);
  });

  it('claims nothing before the parcel truck stands at its dock', async () => {
    w.ready = false;
    w.live.start();
    await w.run(60);
    expect(writes()).toEqual([]);
    w.ready = true;
    await w.run(11);
    expect(writes()[0]).toBe('claim');
  });

  it('tells how many orders wait and when the next one may be picked', async () => {
    reset({ wait: 10 });
    w.server.add(2, ITEMS);
    const at = w.clock.t;
    w.live.start();
    await w.run(5);
    expect(w.state()).toMatchObject({ waiting: 2, nextAt: at + 600, current: null });
    expect(await w.run(700, () => w.state().current !== null)).toBe(true);
    expect(w.state().waiting).toBe(1);
  });

  it('says so when the automatic worker or the shipments are switched off', async () => {
    reset({}, 'DELIVERED');
    w.server.settings = { ...w.server.settings, workerRunning: false };
    w.live.start();
    await w.run(5);
    expect(w.state().notice).toBe('자동 작업자가 멈춰 있어 배송 완료가 기록되지 않아요.');
    w.server.settings = { ...w.server.settings, workerRunning: true, enabled: false };
    await w.run(61);
    expect(w.state().notice).toBe('출고 작업이 꺼져 있어 새 주문이 들어오지 않아요.');
    w.server.settings = { ...w.server.settings, enabled: true };
    await w.run(61);
    expect(w.state().notice).toBeNull();
  });

  it('stops with the reason when the server refuses for good', async () => {
    w.server.before = (call) => {
      if (call === 'PICKING_STARTED') throw new LedgerError('권한이 없습니다.', false, 'FORBIDDEN');
    };
    w.live.start();
    expect(await w.run(60, () => w.server.calls.includes('PICKING_STARTED'))).toBe(true);
    expect(w.state()).toMatchObject({ on: false, current: null, notice: '권한이 없습니다.' });
  });

  it('forgets a lost claim once the orders can be read again', async () => {
    w.live.start();
    loseAnswerOnce('claim');
    await w.run(60, () => w.server.calls.includes('claim'));
    expect(w.state().notice).toBe('서버 응답을 기다리고 있어요.');
    w.server.cancel(id);
    await w.run(11);
    expect(w.state().notice).toBeNull();
  });

  it('only reports a list that cannot be read', async () => {
    w.live.start();
    await w.run(60, () => w.floor().length > 0);
    w.server.before = (call) => {
      if (call === 'list') throw new LedgerError('요청이 거절됐어요.', false, 'BAD_REQUEST');
    };
    expect(await w.run(900, () => w.shipped.length === 1)).toBe(true);
    expect(w.state().on).toBe(true);
  });
});
