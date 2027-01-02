/**
 * Links one center to the stock ledger: racks show the ledger, truck requests change it.
 *
 * The ledger is changed once, when a truck is requested; the 3D work that follows only shows it.
 * A request is never repeated by itself: receipts and transfers are not idempotent on the server.
 */
import { createStore } from 'zustand/vanilla';
import type { Product, ProductCategory } from '../domain/types';
import type { LocalWms } from '../mock/localWms';
import { promisedAt } from '../mock/shipmentStock';
import type { CenterOperations } from './CenterOperations';
import { LedgerError, type CatalogItem, type LedgerApi, type LedgerItem, type LedgerLine, type Movement, type StockAfter } from './ledgerApi';
import { BOX_UNITS, type CenterLink, type KeyValueStore, type Transfer, type TransferLine } from './link';
import { loadUnconfirmed, saveUnconfirmed } from './persistence';
import { rackTargets, stockRacks } from './racking';

export const SHOWN_PRODUCTS = 30;
/** The server takes shipped units off the ledger a moment later; after this time the ledger is right anyway. */
const DEDUCTION_SECONDS = 60;

export interface LiveState {
  /** Ledger stock of this center by product. */
  items: Record<string, LedgerItem>;
  /** Every product of the shop; empty until it was read. */
  catalog: Record<string, CatalogItem>;
  catalogStatus: 'loading' | 'ready' | 'failed';
  movements: Movement[];
  /** Latest successful refresh of the stock, and why a later one failed. */
  stockSyncedAt: number | null;
  stockError: string | null;
  /** The same for the movements: the two are read separately. */
  movementsSyncedAt: number | null;
  movementError: string | null;
  /** Requests to check against the movements before anyone registers them again. */
  unconfirmed: UnconfirmedRequest[];
  /** A receipt or transfer is being registered. */
  busy: boolean;
}

/** A request without a truck that did, or may have, changed the ledger. */
export interface UnconfirmedRequest {
  id: number;
  at: number;
  /** Destination center; null for a receipt. */
  to: string | null;
  name: string;
  line: TransferLine;
  message: string;
  /** The movements were read after the request: it can be checked now. */
  checkable: boolean;
}

/** `unconfirmed`: the refusal is also kept in the store until the user has checked it. */
export type RequestResult = { transfer: Transfer } | { refusal: string; unconfirmed?: true };

/** Shop categories (category_id = main category number × 100) → packing and color of the 3D goods. */
const CATEGORY: Record<number, ProductCategory> = { 1: 'SKINCARE', 2: 'SKINCARE', 3: 'CLEANSING', 4: 'SUNCARE', 5: 'MAKEUP', 6: 'MAKEUP', 7: 'SKINCARE', 8: 'MAKEUP', 9: 'HAIRCARE', 10: 'BODYCARE', 11: 'BODYCARE' };

export class LiveStock {
  readonly store = createStore<LiveState>()(() => ({ items: {}, catalog: {}, catalogStatus: 'loading', movements: [], stockSyncedAt: null, stockError: null, movementsSyncedAt: null, movementError: null, unconfirmed: [], busy: false }));
  /** Grows with every ledger change of this tab: a stock answer from before one is outdated. */
  private epoch = 0;
  private stockReads = 0;
  private movementReads = 0;
  private readingCatalog = false;
  /** The request on its way. Saved before it is sent: a reload must not lose sight of it. */
  private pending: UnconfirmedRequest | null = null;
  /** Shipped units the ledger may still count: over once it is down to `stock`. */
  private deductions: { sku: string; quantity: number; stock: number; until: number }[] = [];

  constructor(
    readonly centerId: string,
    private readonly api: LedgerApi,
    private readonly link: CenterLink,
    private readonly wms: LocalWms,
    private readonly storage: KeyValueStore,
    private readonly now: () => number = () => Date.now() / 1000,
    /** Whether the admin of this center is known to be signed in. Without, nothing is read or shown. */
    private readonly signedIn: () => boolean = () => true,
  ) {
    this.store.setState({ unconfirmed: loadUnconfirmed(storage, centerId) });
  }

  /** First load; throws a LedgerError when a key is wrong or the server cannot be reached. */
  async connect(signal?: AbortSignal): Promise<void> {
    const [items, movements] = await Promise.all([this.api.stock(this.centerId, signal), this.api.movements(this.centerId, signal)]);
    const now = this.now();
    this.store.setState({ items: bySku(items), movements, stockSyncedAt: now, movementsSyncedAt: now });
  }

  /**
   * Only adds colors and products the center has none of: the center runs without it. Large and slow, so
   * it is read once the center is open, and again when the user asks for it after a failure.
   */
  async loadCatalog(): Promise<void> {
    if (this.readingCatalog) return;
    this.readingCatalog = true;
    this.store.setState({ catalogStatus: 'loading' });
    try {
      this.store.setState({ catalog: bySku(await this.api.catalog()), catalogStatus: 'ready' });
    } catch {
      this.store.setState({ catalogStatus: 'failed' });
      return;
    } finally {
      this.readingCatalog = false;
    }
    this.wms.setState(({ products }) => ({ products: Object.fromEntries(Object.keys(products).map((sku) => [sku, this.product(sku)])) }));
  }

  /** Fills the racks. Call after the saved work queues were restored. */
  fillRacks(): void {
    const top = Object.values(this.store.getState().items).sort((a, b) => b.quantity - a.quantity).slice(0, SHOWN_PRODUCTS);
    this.wms.setState({ products: {}, inventory: {} });
    this.addProducts(top.map((i) => i.sku));
    this.placeStock();
  }

  /** Reads the ledger again (online orders change it too). */
  async sync(): Promise<void> {
    if (this.store.getState().busy || !this.signedIn()) return;
    const read = (this.stockReads += 1);
    const { epoch } = this;
    const trucks = this.truckIds();
    try {
      const items = await this.api.stock(this.centerId);
      // Requested meanwhile, here or in another tab: this answer may miss it. The next one will not.
      if (epoch !== this.epoch || trucks !== this.truckIds()) return;
      // Read under an earlier login, or a later read is on its way.
      if (read !== this.stockReads || !this.signedIn()) return;
      this.store.setState({ items: bySku(items), stockSyncedAt: this.now(), stockError: null });
      this.placeStock();
    } catch (err) {
      if (read === this.stockReads && this.signedIn()) this.store.setState({ stockError: messageOf(err) });
    }
  }

  async loadMovements(): Promise<void> {
    if (!this.signedIn()) return;
    const read = (this.movementReads += 1);
    const asked = new Set(this.store.getState().unconfirmed.map((u) => u.id));
    try {
      const movements = await this.api.movements(this.centerId);
      if (read !== this.movementReads || !this.signedIn()) return; // a later read is on its way, or follows the login
      this.store.setState((s) => ({
        movements,
        movementsSyncedAt: this.now(),
        movementError: null,
        unconfirmed: s.unconfirmed.map((u) => (asked.has(u.id) ? { ...u, checkable: true } : u)),
      }));
    } catch (err) {
      if (read === this.movementReads && this.signedIn()) this.store.setState({ movementError: messageOf(err) });
    }
  }

  /** The user compared the request with the movements. */
  confirmChecked(id: number): void {
    this.store.setState((s) => ({ unconfirmed: s.unconfirmed.filter((u) => u.id !== id || !u.checkable) }));
    this.saveRequests();
  }

  /** Puts one more product on the racks. */
  show(sku: string): void {
    this.addProducts([sku]);
    this.placeStock();
  }

  /** A real order was shipped. Call right before it is dropped from the WMS: from then on its units are tracked here. */
  shipped(lines: LedgerLine[]): void {
    for (const { sku, quantity } of lines) {
      const before = this.deductions.filter((d) => d.sku === sku).reduce((sum, d) => sum + d.quantity, 0);
      const stock = (this.store.getState().items[sku]?.quantity ?? 0) - before - quantity;
      this.deductions.push({ sku, quantity, stock, until: this.now() + DEDUCTION_SECONDS });
    }
  }

  requestInbound(ops: CenterOperations, line: TransferLine): Promise<RequestResult> {
    return this.register(
      null,
      line,
      () => this.api.receive(this.centerId, [toUnits(line)]),
      () => ({ transfer: ops.requestInbound([line]) }),
    );
  }

  async requestOutbound(ops: CenterOperations, to: string, line: TransferLine): Promise<RequestResult> {
    const available = ops.availableBoxes(line.sku);
    if (available < line.boxes) return { refusal: `재고 부족 · 보관 랙에 ${available}박스만 있어요.` };
    return this.register(
      to,
      line,
      () => this.api.transfer(this.centerId, to, [toUnits(line)]),
      () => ops.requestOutbound(to, [line]),
    );
  }

  private async register(to: string | null, line: TransferLine, change: () => Promise<StockAfter[]>, sendTruck: () => RequestResult): Promise<RequestResult> {
    if (this.store.getState().busy) return { refusal: '앞선 등록을 처리하고 있어요.' };
    // Whatever the quantity: the first one may be in the ledger already.
    if (this.store.getState().unconfirmed.some((u) => u.line.sku === line.sku && u.to === to)) {
      return { refusal: '같은 상품의 확인이 필요한 등록이 있어 등록하지 않았어요. 입출고 이력에서 먼저 확인하세요.' };
    }
    this.epoch += 1;
    this.store.setState({ busy: true });
    const { unconfirmed } = this.store.getState();
    const request: UnconfirmedRequest = {
      id: Math.max(0, ...unconfirmed.map((u) => u.id)) + 1,
      at: this.now(),
      to,
      name: this.describe(line.sku).name,
      line,
      message: '결과를 받기 전에 화면이 닫혔어요. 재고에 반영됐을 수 있으니 입출고 이력을 확인한 뒤 다시 등록하세요.',
      checkable: false,
    };
    this.pending = request;
    this.saveRequests();
    let result: RequestResult;
    try {
      const changes = await change();
      const items = { ...this.store.getState().items };
      for (const c of changes) {
        if (c.warehouseId === this.centerId) items[c.sku] = { ...this.describe(c.sku), quantity: c.stock };
      }
      this.store.setState({ items });
      result = sendTruck();
      // The ledger has changed all the same: registering again would change it twice.
      if ('refusal' in result) result = this.keepUnconfirmed(request, `재고에는 반영됐지만 트럭을 만들지 못했어요. 다시 등록하지 말고 입출고 이력을 확인하세요. (${result.refusal})`);
      this.placeStock();
    } catch (err) {
      const unsure = !(err instanceof LedgerError) || err.uncertain;
      result = unsure ? this.keepUnconfirmed(request, `${messageOf(err)} 재고에 반영됐을 수 있으니 입출고 이력을 확인한 뒤 다시 등록하세요.`) : { refusal: messageOf(err) };
    }
    this.pending = null;
    this.saveRequests();
    this.epoch += 1;
    this.store.setState({ busy: false });
    if ('refusal' in result) void this.sync();
    void this.loadMovements();
    return result;
  }

  private keepUnconfirmed(request: UnconfirmedRequest, message: string): RequestResult {
    this.store.setState((s) => ({ unconfirmed: [...s.unconfirmed, { ...request, message }] }));
    return { refusal: message, unconfirmed: true };
  }

  private saveRequests(): void {
    const { unconfirmed } = this.store.getState();
    saveUnconfirmed(this.storage, this.centerId, this.pending ? [...unconfirmed, this.pending] : unconfirmed);
  }

  private placeStock(): void {
    const transfers = this.link.list();
    const wms = this.wms.getState();
    // Boxes on their way here may hold products that are not on the racks yet.
    const moving = transfers.filter((t) => t.status !== 'COMPLETED' && (t.to === this.centerId || t.from === this.centerId)).flatMap((t) => t.boxes.map((b) => b.sku));
    this.addProducts([...moving, ...wms.putawayQueue.map((c) => c.sku)]);
    const { items } = this.store.getState();
    const picked = this.picked();
    const targets = rackTargets(Object.keys(this.wms.getState().products), (sku) => items[sku]?.quantity ?? 0, this.centerId, transfers, wms, picked);
    const inventory = stockRacks(wms.inventory, targets, promisedAt(wms.boxAllocations));
    if (inventory !== wms.inventory) this.wms.setState((s) => ({ inventory, inventoryVersion: s.inventoryVersion + 1 }));
  }

  /** Units that left the racks for real orders while the ledger still counts them. */
  private picked(): Record<string, number> {
    const { items } = this.store.getState();
    this.deductions = this.deductions.filter((d) => this.now() < d.until && (items[d.sku]?.quantity ?? 0) > d.stock);
    const picked: Record<string, number> = {};
    const add = (sku: string, units: number) => (picked[sku] = (picked[sku] ?? 0) + units);
    for (const picks of Object.values(this.wms.getState().shipmentPicks)) for (const [sku, units] of Object.entries(picks)) add(sku, units);
    for (const d of this.deductions) add(d.sku, d.quantity);
    return picked;
  }

  private addProducts(skus: string[]): void {
    const { products } = this.wms.getState();
    const added = [...new Set(skus)].filter((sku) => !products[sku]);
    if (added.length) this.wms.setState({ products: { ...products, ...Object.fromEntries(added.map((sku) => [sku, this.product(sku)])) } });
  }

  private describe(sku: string): LedgerItem {
    const { items, catalog } = this.store.getState();
    const known = items[sku] ?? catalog[sku];
    return { sku, name: known?.name ?? `상품 ${sku}`, brand: known?.brand ?? '', quantity: items[sku]?.quantity ?? 0 };
  }

  /** The ledger has no weight or volume: typical values, used by the carrying mini-games only. */
  private product(sku: string): Product {
    const category = CATEGORY[Math.floor((this.store.getState().catalog[sku]?.categoryId ?? 100) / 100)] ?? 'SKINCARE';
    return { sku, barcode: sku, name: this.describe(sku).name, category, weightKg: 0.25, volumeL: 0.4, storageCondition: 'ROOM_TEMP' };
  }

  private truckIds(): string {
    return this.link.list().map((t) => t.id).join();
  }
}

const bySku = <T extends { sku: string }>(rows: T[]): Record<string, T> => Object.fromEntries(rows.map((r) => [r.sku, r]));
const toUnits = (line: TransferLine) => ({ sku: line.sku, quantity: line.boxes * BOX_UNITS });
const messageOf = (err: unknown) => (err instanceof LedgerError ? err.message : '재고를 처리하지 못했어요.');
