/**
 * Lets the floor of one center ship real online orders, one at a time.
 *
 * The WMS on screen does the work; this compares its state with the server's on every tick and records
 * the next step the server is missing. A tote or parcel stays closed until the server confirmed the step
 * before, so the screen is never more than one step ahead. Nothing is sent before start().
 */
import { createStore, type StoreApi } from 'zustand/vanilla';
import type { Order } from '../domain/types';
import type { LocalWms } from '../mock/localWms';
import { PARCEL_DOCK } from './CenterOperations';
import { LedgerError, type LedgerLine, type Shipment, type ShipmentApi, type ShipmentEvent, type ShipmentSettings, type ShipmentStatus } from './ledgerApi';

const LIST_SECONDS = 10;
const SETTINGS_SECONDS = 60;
/** An order is held for two minutes at a time. */
const RENEW_SECONDS = 30;
/** While the login is unknown. */
const LOGIN_SECONDS = 10;
const RETRY_SECONDS = [2, 4, 8, 16, 30];
/** A hidden tab stops the floor: after this long without a step the automatic worker gets the order back. */
const IDLE_SECONDS = 600;
/** The server has no way to give an order back: it stays held until the claim is over. */
const STILL_HELD = '맡아 둔 주문은 최대 2분 뒤에 풀려요. 그 뒤 자동 작업자가 이어받을 수 있어요.';

/** Steps in order; EVENTS[i] leads from FLOW[i] to FLOW[i + 1]. */
const FLOW: ShipmentStatus[] = ['REQUESTED', 'PICKING', 'PICKED', 'PACKING', 'PACKED', 'SHIPPED'];
const EVENTS: ShipmentEvent[] = ['PICKING_STARTED', 'PICKING_COMPLETED', 'PACKING_STARTED', 'PACKING_COMPLETED', 'SHIPPING_COMPLETED'];

export interface LiveOrdersState {
  on: boolean;
  /** The order in progress is finished, then it stops. */
  stopping: boolean;
  /** `orderNumber` is its number on the floor; null until the server confirmed that picking started. */
  current: { shipment: Shipment; orderNumber: string | null } | null;
  /** The floor is a step ahead of the server. */
  confirming: boolean;
  /** Orders waiting to be picked, without the current one. */
  waiting: number;
  /** When the first of them may be picked (epoch seconds). */
  nextAt: number | null;
  notice: string | null;
}

export interface LiveOrdersHooks {
  /** Puts a product on the racks. */
  show(sku: string): void;
  /** The units of a shipped order; called right before it leaves the WMS. */
  shipped(lines: LedgerLine[]): void;
  setParcelTruck(wanted: boolean): void;
  parcelTruckReady(): boolean;
  signedIn(): boolean;
  /** false in a hidden tab, where the floor stands still. */
  visible(): boolean;
  /** Nobody is known to be signed in: ask the server again if it only failed to answer. */
  checkLogin(): void;
  notify(message: string, tone: 'info' | 'success' | 'warn'): void;
}

const OFF: LiveOrdersState = { on: false, stopping: false, current: null, confirming: false, waiting: 0, nextAt: null, notice: null };

export class LiveOrders {
  readonly store: StoreApi<LiveOrdersState> = createStore<LiveOrdersState>()(() => OFF);
  private busy = false;
  private list: Shipment[] = [];
  private settings: ShipmentSettings | null = null;
  private listAt = -Infinity;
  private settingsAt = -Infinity;
  /** The latest list holds orders and was not used for a claim yet. */
  private mayClaim = false;
  private renewAt = 0;
  /** The server refused a step: ask at this time which order is ours, before anything else. */
  private checkAt: number | null = null;
  private failures = 0;
  private retryAt = 0;
  /** PICKING_STARTED was sent and the server has not said otherwise: it may have started the order. */
  private startSent = false;
  private progress = { key: '', at: 0 };
  /** Since when nobody is signed in, or the login was checked last. */
  private awaySince: number | null = null;
  private wasHidden = false;
  /** Times each order was put on the floor: every time it gets a new number. */
  private readonly visits = new Map<number, number>();
  /** Notices by weight: an unanswered request, a failed read, the last thing that happened. */
  private unanswered = false;
  private readError: string | null = null;
  private news: string | null = null;

  constructor(
    private readonly centerId: string,
    private readonly api: ShipmentApi,
    private readonly wms: LocalWms,
    private readonly hooks: LiveOrdersHooks,
    private readonly now: () => number = () => Date.now() / 1000,
  ) {}

  start(): void {
    if (this.store.getState().on) {
      this.store.setState({ stopping: false });
      return;
    }
    this.listAt = this.settingsAt = -Infinity;
    this.mayClaim = false;
    this.list = [];
    this.news = this.readError = null;
    this.answered();
    this.store.setState({ ...OFF, on: true });
  }

  /** Finishes the order in progress first. */
  stop(): void {
    const { on, current } = this.store.getState();
    if (!on) return;
    if (current || this.busy) this.store.setState({ stopping: true });
    else this.turnOff();
  }

  /** Call often. Does at most one request; returns at once while the last one is still on its way. */
  async tick(): Promise<void> {
    if (this.busy) return;
    this.busy = true;
    try {
      await this.next();
    } finally {
      this.busy = false;
      this.publish();
    }
  }

  // ------------------------------------------------------------------ what to do now

  /** The first thing that applies, in this order. */
  private async next(): Promise<void> {
    if (this.state.stopping && !this.current) this.turnOff();
    this.hooks.setParcelTruck(this.state.on);
    if (!this.state.on) return;

    const t = this.now();
    if (!this.hooks.signedIn()) {
      this.awaySince ??= t;
      if (t >= this.awaySince + LOGIN_SECONDS) {
        this.awaySince = t;
        this.hooks.checkLogin();
      }
      return;
    }
    if (this.awaySince !== null) {
      this.awaySince = null;
      this.answered();
      this.renewAt = t;
      this.progress.at = t;
    }

    const requested = this.current?.shipment.status === 'REQUESTED';
    if (this.state.stopping && requested && !this.startSent) {
      this.turnOff(); // the customer can still cancel it
      this.news = STILL_HELD;
      return;
    }
    if (this.isIdle(t)) {
      this.giveUp('10분 동안 진행되지 않아 처리를 멈췄어요. 자동 작업자가 이어받아요.');
      return;
    }

    if (this.state.stopping && requested) {
      if (t >= this.retryAt) await this.checkStart();
      return;
    }
    const nothingSent = !this.current || (requested && !this.startSent);
    if (!this.hooks.visible()) {
      this.wasHidden = true;
      // Nobody would pick it, and the customer could not cancel it any more.
      if (nothingSent) return;
    } else if (this.wasHidden) {
      this.wasHidden = false;
      // The claim may be over by now.
      if (this.current && nothingSent) this.checkAt = t;
      else this.renewAt = t;
    }
    if (this.checkAt !== null) {
      if (t >= this.checkAt) await this.claim();
      return;
    }
    const event = this.missingStep();
    if (event && t >= this.retryAt) return this.record(event);
    if (!event && this.current && t >= Math.max(this.renewAt, this.retryAt)) return this.claim();
    if (t >= this.settingsAt + SETTINGS_SECONDS) return this.readSettings();
    if (t >= this.listAt + LIST_SECONDS) return this.readList();
    if (!this.current && !this.state.stopping && this.mayClaim && this.hooks.parcelTruckReady()) {
      this.mayClaim = false;
      return this.claim();
    }
  }

  /** The step the floor has done and the server does not know. */
  private missingStep(): ShipmentEvent | null {
    const { current } = this;
    if (!current) return null;
    const server = FLOW.indexOf(current.shipment.status);
    return this.floorStep() > server ? EVENTS[server] : null;
  }

  /** Where the order is on the floor, as an index of FLOW. Not there yet: picking has to be started. */
  private floorStep(): number {
    const status = this.current?.orderNumber ? this.wms.getState().orderStatus[this.current.orderNumber] : undefined;
    return Math.max(FLOW.indexOf('PICKING'), FLOW.indexOf(status as ShipmentStatus));
  }

  private isIdle(t: number): boolean {
    const { current } = this;
    if (!current) return false;
    const key = `${current.shipment.id}/${current.shipment.status}/${this.floorStep()}`;
    if (key !== this.progress.key) this.progress = { key, at: t };
    return t >= this.progress.at + IDLE_SECONDS;
  }

  // ------------------------------------------------------------------ requests

  private async record(event: ShipmentEvent): Promise<void> {
    const { id } = this.current!.shipment;
    if (event === 'PICKING_STARTED') this.startSent = true;
    let status: ShipmentStatus;
    try {
      ({ status } = await this.api.recordShipment(id, event));
    } catch (err) {
      this.failed(err);
      return;
    }
    this.answered();
    this.renewAt = this.now() + RENEW_SECONDS;
    this.follow({ ...this.current!.shipment, status });
  }

  /** Takes an order, or asks for more time for the one in progress. */
  private async claim(): Promise<void> {
    const checking = this.checkAt !== null;
    let shipment: Shipment | null;
    try {
      shipment = await this.api.claimShipment(this.centerId);
    } catch (err) {
      this.failed(err);
      if (checking && this.current) this.checkAt = this.retryAt;
      return;
    }
    this.checkAt = null;
    this.unanswered = false;
    // A step the server keeps refusing is repeated at growing intervals, whatever the claims say.
    if (!checking) this.answered();
    this.renewAt = this.now() + RENEW_SECONDS;
    const { current } = this;
    if (current && shipment?.id === current.shipment.id) {
      if (shipment.status === 'REQUESTED') this.startSent = false; // the start never arrived
      this.follow(shipment);
      return;
    }
    if (current) this.letGo('맡은 시간이 지나 자동 작업자가 이어받아요.');
    if (shipment && this.state.stopping) this.news = STILL_HELD;
    else if (shipment) this.take(shipment);
  }

  /** Stopped while the start got no answer: looks whether the server has it. A claim could take another order. */
  private async checkStart(): Promise<void> {
    const { id } = this.current!.shipment;
    let list: Shipment[];
    try {
      list = await this.api.shipments(this.centerId);
    } catch (err) {
      this.failed(err);
      return;
    }
    this.answered();
    const shipment = list.find((s) => s.id === id);
    if (!shipment) {
      this.letGo('취소됐거나 다른 곳에서 처리됐어요.');
      return;
    }
    if (shipment.status === 'REQUESTED') this.startSent = false; // the start never arrived
    this.renewAt = this.now();
    this.follow(shipment);
  }

  private async readList(): Promise<void> {
    await this.read(async () => {
      this.list = await this.api.shipments(this.centerId);
      this.mayClaim = this.list.length > 0;
    });
    this.listAt = this.now(); // from the answer on: a slow server must leave time for the claim
  }

  private async readSettings(): Promise<void> {
    await this.read(async () => {
      this.settings = await this.api.shipmentSettings();
    });
    this.settingsAt = this.now();
  }

  /** A failed read never touches the order in progress; it is repeated at the next turn. */
  private async read(ask: () => Promise<void>): Promise<void> {
    try {
      await ask();
      this.readError = null;
      if (!this.current) this.unanswered = false; // a lost claim: the next one tells
    } catch (err) {
      if (this.hooks.signedIn()) this.readError = messageOf(err);
    }
  }

  private answered(): void {
    this.failures = 0;
    this.retryAt = 0;
    this.checkAt = null;
    this.unanswered = false;
  }

  private failed(err: unknown): void {
    if (!this.hooks.signedIn()) return; // goes on after the login
    this.retryAt = this.now() + RETRY_SECONDS[Math.min(this.failures, RETRY_SECONDS.length - 1)];
    this.failures += 1;
    if (!(err instanceof LedgerError) || err.uncertain) {
      this.unanswered = true;
      return;
    }
    this.unanswered = false;
    if (err.code === 'SHIPMENT_NOT_CLAIMED' || err.code === 'SHIPMENT_STEP_INVALID') this.checkAt = this.now();
    else if (err.code === 'SHIPMENT_CANCELED') this.letGo('취소된 주문이에요.');
    else this.giveUp(err.message);
  }

  // ------------------------------------------------------------------ the order in progress

  private take(shipment: Shipment): void {
    this.startSent = false;
    this.progress = { key: '', at: this.now() };
    this.news = null;
    this.answered();
    this.current = { shipment, orderNumber: null };
    if (shipment.status !== 'REQUESTED') this.putOnFloor();
  }

  /** The server told where the order is. */
  private follow(shipment: Shipment): void {
    const { orderNumber } = this.current!;
    this.current = { shipment, orderNumber };
    const server = FLOW.indexOf(shipment.status);
    if (shipment.status === 'SHIPPED' || shipment.status === 'DELIVERED') {
      this.finish();
      return;
    }
    if (!orderNumber) {
      if (shipment.status !== 'REQUESTED') this.putOnFloor();
      return;
    }
    const floor = this.floorStep();
    // A packer may have put the tote back: the order is packed from there, as the server expects.
    const sameTote = shipment.status === 'PACKING' && FLOW[floor] === 'PICKED';
    if (server > floor && !sameTote) {
      this.wms.getState().dropOrder(orderNumber);
      this.putOnFloor();
    } else if (server >= floor) {
      this.wms.getState().openStage(orderNumber);
    }
  }

  /** The place where the work goes on from the step the server is at. */
  private putOnFloor(): void {
    const { shipment } = this.current!;
    const visit = (this.visits.get(shipment.orderId) ?? 0) + 1;
    this.visits.set(shipment.orderId, visit);
    const orderNumber = `ORD-${shipment.orderId}${visit > 1 ? `-${visit}` : ''}`;
    for (const sku of new Set(shipment.items.map((i) => i.sku))) this.hooks.show(sku);
    const order: Order = {
      orderNumber,
      status: 'PENDING',
      priority: 1,
      items: shipment.items.map((i) => ({ sku: i.sku, quantity: i.quantity, ...(i.lotCode && { lot: { code: i.lotCode, expiresOn: i.expiresOn } }) })),
      shipment: { id: shipment.id, dock: PARCEL_DOCK },
    };
    this.wms.getState().attachShipment(order, shipment.status === 'PACKED' ? 'PACKED' : shipment.status === 'PICKING' ? 'PENDING' : 'PICKED');
    this.current = { shipment, orderNumber };
  }

  private finish(): void {
    const { shipment } = this.current!;
    const units = new Map<string, number>();
    for (const i of shipment.items) units.set(i.sku, (units.get(i.sku) ?? 0) + i.quantity);
    this.hooks.shipped([...units].map(([sku, quantity]) => ({ sku, quantity })));
    this.clear();
    this.hooks.notify(`주문 ${shipment.orderId} 출고를 마쳤어요.`, 'success');
  }

  /** The order is not ours any more; the next one may come. */
  private letGo(reason: string): void {
    this.news = `주문 ${this.current!.shipment.orderId} · ${reason}`;
    this.clear();
    this.hooks.notify(this.news, 'warn');
  }

  private giveUp(reason: string): void {
    this.turnOff();
    this.news = reason;
    this.hooks.notify(reason, 'warn');
  }

  private clear(): void {
    const orderNumber = this.current?.orderNumber;
    if (orderNumber) this.wms.getState().dropOrder(orderNumber);
    this.current = null;
    this.answered();
    this.listAt = -Infinity; // look for the next one right away
  }

  private turnOff(): void {
    this.clear();
    this.hooks.setParcelTruck(false);
    this.store.setState({ on: false, stopping: false });
    this.publish();
  }

  // ------------------------------------------------------------------ state

  private get state(): LiveOrdersState {
    return this.store.getState();
  }

  private get current(): LiveOrdersState['current'] {
    return this.state.current;
  }

  private set current(current: LiveOrdersState['current']) {
    this.store.setState({ current });
  }

  private publish(): void {
    const { on, current } = this.state;
    const waiting = on ? this.list.filter((s) => s.status === 'REQUESTED' && s.id !== current?.shipment.id) : [];
    const next: Partial<LiveOrdersState> = {
      confirming: !!current?.orderNumber && this.missingStep() !== null,
      waiting: waiting.length,
      nextAt: waiting.length && this.settings ? Math.min(...waiting.map((s) => s.statusChangedAt)) + this.settings.waitMinutes * 60 : null,
      notice: this.notice(on),
    };
    if (Object.entries(next).some(([k, v]) => this.state[k as keyof LiveOrdersState] !== v)) this.store.setState(next);
  }

  private notice(on: boolean): string | null {
    if (!on) return this.news;
    if (this.unanswered) return '서버 응답을 기다리고 있어요.';
    if (this.readError) return this.readError;
    if (this.settings && !this.settings.workerRunning) return '자동 작업자가 멈춰 있어 배송 완료가 기록되지 않아요.';
    if (this.settings && !this.settings.enabled) return '출고 작업이 꺼져 있어 새 주문이 들어오지 않아요.';
    return this.news;
  }
}

const messageOf = (err: unknown) => (err instanceof LedgerError ? err.message : '출고 작업을 읽지 못했어요.');
