import { describe, expect, it } from 'vitest';
import { getNavGrid } from '../game/navigation/navigation';
import { NpcManager } from '../game/npc/NpcManager';
import { buildNpcProfiles } from '../game/services';
import { zoneAt } from '../game/world/layout';
import { LocalTaskSource } from '../mock/localTaskSource';
import { createLocalWms } from '../mock/localWms';
import { loadSeedDataset } from '../mock/seed';
import { CenterOperations } from './CenterOperations';
import { findCenter } from './centers';
import { LedgerError, type CatalogItem, type LedgerApi, type LedgerLine } from './ledgerApi';
import { LocalCenterLink, memoryStore } from './link';
import { LiveStock } from './liveStock';
import { restoreCenter, saveCenter } from './persistence';

/** The server's ledger, shared by every center like the real one. */
class FakeLedger {
  readonly stockOf: Record<string, Record<string, number>>;
  posts = 0;
  /** Runs before a call answers. */
  before: (call: 'stock' | 'change' | 'movements' | 'catalog') => Promise<void> | void = () => undefined;
  constructor() {
    const products = Object.fromEntries(Array.from({ length: 40 }, (_, i) => [String(1001 + i), 200 - i]));
    this.stockOf = { 'DC-01': { ...products }, 'DC-04': { ...products } };
  }
  api(): LedgerApi {
    const change = async (deltas: [string, number][], lines: LedgerLine[]) => {
      this.posts += 1;
      await this.before('change');
      for (const [id, sign] of deltas) for (const l of lines) if ((this.stockOf[id][l.sku] ?? 0) + sign * l.quantity < 0) throw new LedgerError('재고가 부족해요.', false);
      return deltas.flatMap(([id, sign]) => lines.map((l) => ({ warehouseId: id, sku: l.sku, stock: (this.stockOf[id][l.sku] = (this.stockOf[id][l.sku] ?? 0) + sign * l.quantity) })));
    };
    return {
      stock: async (id: string) => {
        const rows = Object.entries(this.stockOf[id]).filter(([, q]) => q > 0).map(([sku, quantity]) => ({ sku, name: `상품${sku}`, brand: 'B', quantity }));
        await this.before('stock');
        return rows;
      },
      movements: async () => {
        await this.before('movements');
        return [];
      },
      catalog: async () => {
        await this.before('catalog');
        return [{ sku: '9999', name: '품절 상품', brand: 'B', categoryId: 501 }];
      },
      receive: (id: string, lines: LedgerLine[]) => change([[id, 1]], lines),
      transfer: (from: string, to: string, lines: LedgerLine[]) => change([[from, -1], [to, 1]], lines),
    } as unknown as LedgerApi;
  }
}

function world() {
  const clock = { t: 1_000_000 };
  const storage = memoryStore();
  return { clock, signedIn: true, now: () => clock.t, storage, link: new LocalCenterLink(storage, () => clock.t), ledger: new FakeLedger() };
}

async function open(w: ReturnType<typeof world>, id: string, npcCount = 5) {
  const random = () => 0.42;
  const wms = createLocalWms(w.now, random);
  const dataset = loadSeedDataset();
  wms.getState().load({ ...dataset, products: [], inventory: [] }, { connected: true });
  const live = new LiveStock(id, w.ledger.api(), w.link, wms, w.storage, w.now, () => w.signedIn);
  await live.connect();
  restoreCenter(w.storage, id, wms, w.link.list(), w.now());
  live.fillRacks();
  await live.loadCatalog();
  const save = () => saveCenter(w.storage, id, wms);
  const ops = new CenterOperations(findCenter(id)!, w.link, wms, { now: w.now, save });
  ops.tick();
  const tasks = new LocalTaskSource(wms, random);
  const nav = getNavGrid();
  const npcs = new NpcManager(buildNpcProfiles(dataset.npcs, npcCount, tasks, nav), nav, tasks, zoneAt, random);
  const units = (sku: string) => Object.values(wms.getState().inventory).reduce((s, r) => s + (r.sku === sku ? r.quantity : 0), 0);
  const run = (seconds: number, done: () => boolean) => {
    for (let i = 0; i < seconds * 10 && !done(); i += 1) {
      w.clock.t += 0.1;
      npcs.update(0.1, null);
      if (i % 5 === 0) ops.tick();
    }
    ops.tick();
  };
  return { wms, live, ops, units, run, save };
}

const SKU = '1001';
const transferOf = (r: Awaited<ReturnType<LiveStock['requestInbound']>>) => {
  if ('refusal' in r) throw new Error(r.refusal);
  return r.transfer;
};

/** A worker takes a real order from the racks on screen. */
function pickShipment({ wms }: Awaited<ReturnType<typeof open>>, orderNumber: string, quantity: number) {
  const s = wms.getState();
  s.attachShipment({ orderNumber, status: 'PENDING', priority: 1, items: [{ sku: SKU, quantity }], shipment: { id: 1, dock: 'OUT-03' } }, 'PENDING');
  s.reserveOrder('N');
  s.apply({ type: 'PICK_CONFIRMED', orderNumber, locationCode: new LocalTaskSource(wms).shipmentSlot(SKU, quantity).code, sku: SKU, quantity }, 'N');
}

describe('live stock', () => {
  it('opens without waiting for the product list, which corrects the goods on the racks later', async () => {
    const w = world();
    const wms = createLocalWms(w.now, () => 0.42);
    wms.getState().load({ ...loadSeedDataset(), products: [], inventory: [] }, { connected: true });
    let answer: (rows: CatalogItem[]) => void = () => undefined;
    let asked = 0;
    const api = { ...w.ledger.api(), catalog: () => ((asked += 1), new Promise<CatalogItem[]>((resolve) => (answer = resolve))) } as unknown as LedgerApi;
    const live = new LiveStock('DC-01', api, w.link, wms, w.storage, w.now);
    await live.connect();
    live.fillRacks();
    expect([asked, live.store.getState().catalogStatus, wms.getState().products['1001'].category]).toEqual([0, 'loading', 'SKINCARE']); // the list would slow down the other reads

    const loading = live.loadCatalog();
    const before = wms.getState();
    answer([{ sku: '1001', name: '립스틱', brand: 'B', categoryId: 501 }, { sku: '9999', name: '품절 상품', brand: 'B', categoryId: 101 }]);
    await loading;
    const { products, inventory } = wms.getState();
    // The ledger's name stays; only products on the racks are touched.
    expect(products['1001']).toMatchObject({ name: '상품1001', category: 'MAKEUP' });
    expect(Object.keys(products)).toEqual(Object.keys(before.products));
    expect(inventory).toBe(before.inventory);
    expect(live.store.getState().catalog['9999'].name).toBe('품절 상품');
  });

  it('says when the product list could not be read, and reads it again on request, once at a time', async () => {
    const w = world();
    let asked = 0;
    w.ledger.before = (call) => {
      if (call !== 'catalog') return;
      asked += 1;
      if (asked === 1) throw new LedgerError('연결 실패', true);
    };
    const { live, wms } = await open(w, 'DC-01');
    const { products, inventory } = wms.getState();
    expect(live.store.getState()).toMatchObject({ catalog: {}, catalogStatus: 'failed', stockError: null, movementError: null });

    const twice = [live.loadCatalog(), live.loadCatalog()];
    expect(live.store.getState().catalogStatus).toBe('loading');
    await Promise.all(twice);
    expect(asked).toBe(2);
    expect(live.store.getState()).toMatchObject({ catalogStatus: 'ready', catalog: { '9999': { name: '품절 상품' } } });
    expect(Object.keys(wms.getState().products)).toEqual(Object.keys(products));
    expect(wms.getState().inventory).toBe(inventory);
  });

  it('shows the 30 largest products of the ledger; others on request, also sold-out ones', async () => {
    const c = await open(world(), 'DC-01', 0);
    expect(Object.keys(c.wms.getState().products)).toHaveLength(30);
    expect(c.units(SKU)).toBe(200);
    c.live.show('1040');
    c.live.show('9999');
    expect(c.units('1040')).toBe(161);
    expect(c.wms.getState().products['9999']).toMatchObject({ name: '품절 상품', category: 'MAKEUP' });
  });

  it('books a receipt once, shows it only after putaway, and never counts it twice over a reload', async () => {
    const w = world();
    const c = await open(w, 'DC-01');
    const t = transferOf(await c.live.requestInbound(c.ops, { sku: SKU, boxes: 3 }));
    expect(w.ledger.stockOf['DC-01'][SKU]).toBe(260);
    expect(c.units(SKU)).toBe(200);
    await c.live.sync();
    expect(c.units(SKU)).toBe(200);

    c.run(900, () => c.wms.getState().putawayQueue.length > 0);
    const standing = c.units(SKU);
    c.save();
    const again = await open(w, 'DC-01');
    expect(again.units(SKU)).toBe(standing);
    again.run(1800, () => again.units(SKU) === 260);
    expect(again.units(SKU)).toBe(260);
    expect(w.link.list().find((x) => x.id === t.id)!.status).toBe('COMPLETED');
    await again.live.sync();
    expect(again.units(SKU)).toBe(260);
    expect(w.ledger.posts).toBe(1);
  });

  it('moves stock between two centers; racks and ledger agree at the end', async () => {
    const w = world();
    const from = await open(w, 'DC-01');
    const to = await open(w, 'DC-04');
    transferOf(await from.live.requestOutbound(from.ops, 'DC-04', { sku: SKU, boxes: 2 }));
    expect([w.ledger.stockOf['DC-01'][SKU], w.ledger.stockOf['DC-04'][SKU]]).toEqual([160, 240]);
    await from.live.sync();
    await to.live.sync();
    expect([from.units(SKU), to.units(SKU)]).toEqual([200, 200]); // nothing carried yet
    from.run(1800, () => w.link.list()[0].status !== 'RESERVED');
    to.run(1800, () => to.units(SKU) === 240);
    await from.live.sync();
    await to.live.sync();
    expect([from.units(SKU), to.units(SKU)]).toEqual([160, 240]);
  });

  it('follows online orders, and boxes already promised to a truck can still be picked', async () => {
    const w = world();
    const c = await open(w, 'DC-01');
    transferOf(await c.live.requestOutbound(c.ops, 'DC-04', { sku: SKU, boxes: 3 }));
    w.ledger.stockOf['DC-01'][SKU] = 3; // sold online
    await c.live.sync();
    expect(c.units(SKU)).toBe(63);
    c.run(2400, () => w.link.list()[0].status !== 'RESERVED');
    expect(w.link.list()[0].status).toBe('IN_TRANSIT');
    expect(c.units(SKU)).toBe(3);
  });

  it.each(['before', 'after'])('still finds every box of a transfer when real orders took single units %s it was registered', async (when) => {
    const w = world();
    w.ledger.stockOf['DC-01'][SKU] = 240;
    const c = await open(w, 'DC-01');
    const register = async () => transferOf(await c.live.requestOutbound(c.ops, 'DC-04', { sku: SKU, boxes: 11 }));
    if (when === 'after') await register();
    pickShipment(c, 'ORD-1', 1);
    pickShipment(c, 'ORD-2', 1);
    if (when === 'before') await register();
    await c.live.sync();
    c.run(3600, () => w.link.list()[0].status !== 'RESERVED');
    expect(w.link.list()[0].status).toBe('IN_TRANSIT');
    expect(c.units(SKU)).toBe(18);
  });

  it('sends no truck when the ledger refuses or its answer is lost', async () => {
    const w = world();
    const c = await open(w, 'DC-01', 0);
    w.ledger.stockOf['DC-01'][SKU] = 10; // sold since the last refresh
    expect(await c.live.requestOutbound(c.ops, 'DC-04', { sku: SKU, boxes: 2 })).toEqual({ refusal: '재고가 부족해요.' });
    w.ledger.before = (call) => {
      if (call === 'change') throw new LedgerError('재고 서버에 연결하지 못했어요.', true);
    };
    const lost = await c.live.requestInbound(c.ops, { sku: SKU, boxes: 1 });
    expect(lost).toMatchObject({ refusal: expect.stringContaining('입출고 이력을 확인') });
    expect(w.ledger.posts).toBe(2);
    expect(w.link.list()).toEqual([]);
    expect(c.live.store.getState().busy).toBe(false);
  });

  it('keeps a request with an unknown outcome until the movements were read after it', async () => {
    const w = world();
    const c = await open(w, 'DC-01', 0);
    const state = () => c.live.store.getState();
    let offline = true;
    w.ledger.before = (call) => {
      if (offline && call !== 'stock') throw new LedgerError('재고 서버에 연결하지 못했어요.', true);
    };
    expect(await c.live.requestOutbound(c.ops, 'DC-04', { sku: SKU, boxes: 2 })).toMatchObject({ unconfirmed: true });
    await c.live.loadMovements();
    expect(state().unconfirmed).toMatchObject([{ to: 'DC-04', name: '상품1001', line: { sku: SKU, boxes: 2 }, checkable: false }]);
    const [{ id }] = state().unconfirmed;
    c.live.confirmChecked(id);
    expect(state().unconfirmed).toHaveLength(1);
    offline = false;
    await c.live.loadMovements();
    expect(state().unconfirmed).toMatchObject([{ checkable: true }]);
    c.live.confirmChecked(id);
    expect(state().unconfirmed).toEqual([]);
  });

  it('does not register the same product, kind and destination again before the unknown one was checked', async () => {
    const w = world();
    const c = await open(w, 'DC-01', 0);
    // The ledger books the receipt, but its answer is lost.
    const api = w.ledger.before;
    w.ledger.before = (call) => {
      if (call !== 'change') return;
      w.ledger.stockOf['DC-01'][SKU] += 200;
      throw new LedgerError('재고 서버에 연결하지 못했어요.', true);
    };
    await c.live.requestInbound(c.ops, { sku: SKU, boxes: 10 });
    w.ledger.before = api;
    const next = await open(w, 'DC-01', 0); // another admin takes over in this browser
    for (const boxes of [10, 3]) {
      expect(await next.live.requestInbound(next.ops, { sku: SKU, boxes })).toEqual({ refusal: expect.stringContaining('먼저 확인하세요') });
    }
    expect([w.ledger.posts, w.ledger.stockOf['DC-01'][SKU]]).toEqual([1, 400]);
    transferOf(await next.live.requestInbound(next.ops, { sku: '1002', boxes: 1 }));
    transferOf(await next.live.requestOutbound(next.ops, 'DC-04', { sku: SKU, boxes: 1 }));
    await next.live.loadMovements();
    next.live.confirmChecked(next.live.store.getState().unconfirmed[0].id);
    transferOf(await next.live.requestInbound(next.ops, { sku: SKU, boxes: 1 }));
  });

  it('keeps the warning over a reload, also one while the answer is awaited', async () => {
    const w = world();
    const c = await open(w, 'DC-01', 0);
    w.ledger.before = (call) => {
      if (call === 'change') throw new LedgerError('재고 서버에 연결하지 못했어요.', true);
    };
    await c.live.requestInbound(c.ops, { sku: SKU, boxes: 1 });
    w.ledger.before = (call) => (call === 'change' ? new Promise<void>(() => {}) : undefined);
    void c.live.requestOutbound(c.ops, 'DC-04', { sku: SKU, boxes: 2 }); // the page closes before the answer

    const again = await open(w, 'DC-01', 0);
    const state = () => again.live.store.getState();
    expect(state().unconfirmed).toMatchObject([
      { id: 1, to: null, line: { boxes: 1 }, checkable: false },
      { id: 2, to: 'DC-04', line: { boxes: 2 }, checkable: false, message: expect.stringContaining('화면이 닫혔어요') },
    ]);
    expect((await open(w, 'DC-04', 0)).live.store.getState().unconfirmed).toEqual([]);
    await again.live.loadMovements();
    again.live.confirmChecked(1);
    again.live.confirmChecked(2);
    expect((await open(w, 'DC-01', 0)).live.store.getState().unconfirmed).toEqual([]);
  });

  it('leaves no warning after a clear answer, nor for damaged saved data', async () => {
    const w = world();
    const c = await open(w, 'DC-01', 0);
    transferOf(await c.live.requestInbound(c.ops, { sku: SKU, boxes: 1 }));
    w.ledger.stockOf['DC-01'][SKU] = 0;
    expect(await c.live.requestOutbound(c.ops, 'DC-04', { sku: SKU, boxes: 1 })).toEqual({ refusal: '재고가 부족해요.' });
    expect((await open(w, 'DC-01', 0)).live.store.getState().unconfirmed).toEqual([]);
    w.storage.setItem('vw.unconfirmed.v1.DC-01', '[null]');
    expect((await open(w, 'DC-01', 0)).live.store.getState().unconfirmed).toEqual([]);
  });

  it('does not let movements read before a request confirm it', async () => {
    const w = world();
    const c = await open(w, 'DC-01', 0);
    const answers: (() => void)[] = [];
    w.ledger.before = (call) => {
      if (call === 'movements') return new Promise<void>((r) => answers.push(r));
      if (call === 'change') throw new LedgerError('재고 서버에 연결하지 못했어요.', true);
    };
    const old = c.live.loadMovements();
    await c.live.requestInbound(c.ops, { sku: SKU, boxes: 1 });
    answers[0]();
    await old;
    expect(c.live.store.getState().unconfirmed).toMatchObject([{ to: null, checkable: false }]);
  });

  it('warns when the ledger changed but no truck could be made', async () => {
    const w = world();
    const c = await open(w, 'DC-01', 0);
    w.ledger.before = (call) => {
      if (call === 'change') c.wms.setState({ inventory: {} }); // carried off meanwhile
    };
    const result = await c.live.requestOutbound(c.ops, 'DC-04', { sku: SKU, boxes: 2 });
    expect(result).toMatchObject({ unconfirmed: true, refusal: expect.stringContaining('다시 등록하지 말고') });
    expect(w.ledger.stockOf['DC-01'][SKU]).toBe(160);
    expect(w.link.list()).toEqual([]);
    expect(c.live.store.getState().unconfirmed).toHaveLength(1);
  });

  it('reports stock and movement refreshes separately', async () => {
    const w = world();
    const c = await open(w, 'DC-01', 0);
    const start = w.clock.t;
    let broken = 'stock';
    w.ledger.before = (call) => {
      if (call === broken) throw new LedgerError('재고 서버에 연결하지 못했어요.', true);
    };
    w.clock.t += 60;
    await Promise.all([c.live.sync(), c.live.loadMovements()]);
    expect(c.live.store.getState()).toMatchObject({ stockError: '재고 서버에 연결하지 못했어요.', stockSyncedAt: start, movementError: null, movementsSyncedAt: start + 60 });
    broken = 'movements';
    w.clock.t += 60;
    await Promise.all([c.live.sync(), c.live.loadMovements()]);
    expect(c.live.store.getState()).toMatchObject({ stockError: null, stockSyncedAt: start + 120, movementError: '재고 서버에 연결하지 못했어요.', movementsSyncedAt: start + 60 });
  });

  it('registers a double click once and drops a stock answer from before the request', async () => {
    const w = world();
    const c = await open(w, 'DC-01', 0);
    let answer = () => {};
    w.ledger.before = (call) => (call === 'stock' ? new Promise<void>((r) => (answer = r)) : undefined);
    const old = c.live.sync(); // read before the receipt
    const [first, second] = await Promise.all([c.live.requestInbound(c.ops, { sku: SKU, boxes: 1 }), c.live.requestInbound(c.ops, { sku: SKU, boxes: 1 })]);
    expect(first).toHaveProperty('transfer');
    expect(second).toHaveProperty('refusal');
    answer();
    await old;
    expect(w.ledger.posts).toBe(1);
    expect(c.live.store.getState().items[SKU].quantity).toBe(220);
    expect(c.units(SKU)).toBe(200);
  });

  it('reads nothing while nobody is signed in, and drops answers from before', async () => {
    const w = world();
    const c = await open(w, 'DC-01', 0);
    const reads: string[] = [];
    const answers: (() => void)[] = [];
    w.ledger.before = (call) => {
      if (call === 'change') {
        w.signedIn = false; // the login was refused right before the change
        throw new LedgerError('등록하지 않았어요.', false);
      }
      reads.push(call);
      return new Promise<void>((r) => answers.push(r));
    };
    w.ledger.stockOf['DC-01'][SKU] = 7;
    const old = [c.live.sync(), c.live.loadMovements()];
    expect(await c.live.requestInbound(c.ops, { sku: SKU, boxes: 1 })).toEqual({ refusal: '등록하지 않았어요.' });
    expect(reads).toEqual(['stock', 'movements']);
    answers.forEach((r) => r());
    await Promise.all(old);
    expect(c.live.store.getState()).toMatchObject({ items: { [SKU]: { quantity: 200 } }, unconfirmed: [], stockError: null });
    w.signedIn = true;
    w.ledger.before = () => undefined;
    await c.live.sync();
    expect(c.live.store.getState().items[SKU].quantity).toBe(7);
  });

  it('keeps the last stock and says so when a refresh fails', async () => {
    const w = world();
    const c = await open(w, 'DC-01', 0);
    w.ledger.before = () => {
      throw new LedgerError('재고 서버에 연결하지 못했어요.', true);
    };
    await c.live.sync();
    expect(c.live.store.getState().stockError).toBe('재고 서버에 연결하지 못했어요.');
    expect(c.units(SKU)).toBe(200);
  });

  it('does not put picked units back on the racks when the ledger is read again', async () => {
    const w = world();
    const c = await open(w, 'DC-01', 0);
    pickShipment(c, 'ORD-1', 3); // the ledger still holds 200
    expect(c.units(SKU)).toBe(197);
    await c.live.sync();
    expect(c.units(SKU)).toBe(197);
    c.live.shipped([{ sku: SKU, quantity: 3 }]);
    c.wms.getState().dropOrder('ORD-1');
    await c.live.sync();
    expect(c.units(SKU)).toBe(197); // shipped, not deducted yet
    w.ledger.stockOf['DC-01'][SKU] = 197;
    await c.live.sync();
    expect(c.units(SKU)).toBe(197); // not taken off twice
    w.ledger.stockOf['DC-01'][SKU] = 190;
    await c.live.sync();
    expect(c.units(SKU)).toBe(190);
  });

  it('shows the ledger again a minute after shipping when the deduction never comes', async () => {
    const w = world();
    const c = await open(w, 'DC-01', 0);
    pickShipment(c, 'ORD-1', 3);
    c.live.shipped([{ sku: SKU, quantity: 2 }, { sku: SKU, quantity: 1 }]); // two lots
    c.wms.getState().dropOrder('ORD-1');
    w.clock.t += 59;
    await c.live.sync();
    expect(c.units(SKU)).toBe(197);
    w.clock.t += 1;
    await c.live.sync();
    expect(c.units(SKU)).toBe(200);
  });

  it('follows two orders of one product that are deducted one after the other', async () => {
    const w = world();
    const c = await open(w, 'DC-01', 0);
    for (const [order, quantity] of [['ORD-1', 3], ['ORD-2', 2]] as const) {
      pickShipment(c, order, quantity);
      c.live.shipped([{ sku: SKU, quantity }]);
      c.wms.getState().dropOrder(order);
    }
    for (const stock of [200, 197, 195]) {
      w.ledger.stockOf['DC-01'][SKU] = stock;
      await c.live.sync();
      expect(c.units(SKU)).toBe(195);
    }
  });
});
