/**
 * Runs one center of the network: gives arriving trucks a dock, turns their boxes into the WMS's
 * receiving and shipping work, and reports loaded / unloaded boxes back to the link.
 *
 * Progress is reconciled from the WMS state on every tick instead of being pushed per action, so a
 * missed report is simply sent again on the next tick.
 */
import { createStore } from 'zustand/vanilla';
import type { LocalWms } from '../mock/localWms';
import { DOCKS } from '../game/world/layoutData';
import { placeName, type Center } from './centers';
import { BOX_UNITS, type CenterLink, type Transfer, type TransferLine } from './link';

/** Seconds a truck takes to back up to its dock, and to drive out of the yard. */
export const TRUCK_ARRIVE = 8;
export const TRUCK_LEAVE = 8;

/** Where the parcels of real orders leave (center/liveOrders.ts). */
export const PARCEL_DOCK = 'OUT-03';

export type Direction = 'in' | 'out';

export interface DockedTruck {
  dock: string;
  direction: Direction;
  /** null: the parcel truck. */
  transfer: Transfer | null;
  phase: 'arriving' | 'docked' | 'leaving';
  /** 0–1 within arriving / leaving. */
  progress: number;
}

const DOCK_IDS: Record<Direction, string[]> = {
  in: DOCKS.items.filter((d) => d.side === 'west').map((d) => d.id),
  out: DOCKS.items.filter((d) => d.side === 'east').map((d) => d.id),
};

/** The truck standing at a dock of `centerId` for this transfer, if any. */
export function truckOf(t: Transfer, centerId: string, now: number): (DockedTruck & { transfer: Transfer }) | null {
  const visits = [
    { direction: 'out' as const, here: t.from === centerId, dock: t.outDock, at: t.outDockAt, left: t.departedAt },
    { direction: 'in' as const, here: t.to === centerId, dock: t.inDock, at: t.inDockAt, left: t.completedAt },
  ];
  for (const v of visits) {
    if (!v.here || !v.dock || v.at === null) continue;
    const drive = driveOf(v.at, v.left, now);
    if (drive) return { dock: v.dock, direction: v.direction, transfer: t, ...drive };
  }
  return null;
}

/** Where a truck is that stands at its dock from `at` until `left`; null once it is out of the yard. */
function driveOf(at: number, left: number | null, now: number): Pick<DockedTruck, 'phase' | 'progress'> | null {
  if (left !== null) return now < left + TRUCK_LEAVE ? { phase: 'leaving', progress: (now - left) / TRUCK_LEAVE } : null;
  if (now < at) return { phase: 'arriving', progress: Math.max(0, 1 - (at - now) / TRUCK_ARRIVE) };
  return { phase: 'docked', progress: 1 };
}

export interface CenterOptions {
  now?: () => number;
  notify?: (message: string, tone: 'info' | 'success') => void;
  /** Called when boxes moved, so the center is saved together with the network. */
  save?: () => void;
}

export class CenterOperations {
  /** Snapshot for the UI and the 3D trucks, renewed on every tick. */
  readonly store = createStore<{ transfers: Transfer[] }>()(() => ({ transfers: [] }));
  private readonly now: () => number;
  private readonly announced = new Set<string>();
  private parcelWanted = false;
  private parcel: { at: number; left: number | null } | null = null;

  constructor(
    readonly center: Center,
    private readonly link: CenterLink,
    private readonly wms: LocalWms,
    private readonly options: CenterOptions = {},
  ) {
    this.now = options.now ?? (() => Date.now() / 1000);
    // Trucks already gone or docked when the center opens are not news.
    for (const t of this.mine()) {
      if (t.departedAt !== null) this.announced.add(`${t.id}-left`);
      if (t.completedAt !== null) this.announced.add(`${t.id}-done`);
    }
  }

  trucks(): DockedTruck[] {
    const t = this.now();
    const transfers: DockedTruck[] = this.store.getState().transfers.flatMap((x) => truckOf(x, this.center.id, t) ?? []);
    const parcel = this.parcelTruck();
    return parcel ? [...transfers, parcel] : transfers;
  }

  /** Real orders need a truck at their dock; it comes as soon as the dock is free and stays until it is no longer wanted. */
  setParcelTruck(wanted: boolean): void {
    this.parcelWanted = wanted;
  }

  parcelTruckReady(): boolean {
    return this.parcelTruck()?.phase === 'docked';
  }

  tick(): void {
    this.reportProgress();
    this.moveParcelTruck();
    this.assignDocks();
    const transfers = this.mine();
    this.openWork(transfers);
    this.announce(transfers);
    this.store.setState({ transfers });
  }

  /** Boxes of a SKU in the storage racks that no open transfer needs yet. */
  availableBoxes(sku: string): number {
    const { inventory, orderStatus } = this.wms.getState();
    let boxes = 0;
    for (const r of Object.values(inventory)) if (r.sku === sku && !r.locationCode.startsWith('P')) boxes += Math.floor(r.quantity / BOX_UNITS);
    for (const t of this.mine()) {
      if (t.from !== this.center.id || t.status !== 'RESERVED') continue;
      boxes -= t.boxes.filter((b) => b.sku === sku && !b.loaded && ['PENDING', 'ALLOCATED'].includes(orderStatus[b.id] ?? 'PENDING')).length;
    }
    return Math.max(0, boxes);
  }

  /** Delivery from a supplier to this center. */
  requestInbound(lines: TransferLine[]): Transfer {
    const transfer = this.link.create(null, this.center.id, lines);
    this.tick();
    return transfer;
  }

  /** Stock of this center to another one. */
  requestOutbound(to: string, lines: TransferLine[]): { transfer: Transfer } | { refusal: string } {
    const short = lines.find((l) => this.availableBoxes(l.sku) < l.boxes);
    if (short) return { refusal: `재고 부족 · 보관 랙에 ${this.wms.getState().products[short.sku]?.name ?? short.sku} ${this.availableBoxes(short.sku)}박스만 있어요.` };
    const transfer = this.link.create(this.center.id, to, lines);
    this.tick();
    return { transfer };
  }

  private mine(): Transfer[] {
    return this.link.list().filter((t) => t.from === this.center.id || t.to === this.center.id);
  }

  /** WMS → link: parcels on the truck, cartons received. */
  private reportProgress(): void {
    const { orderStatus, asnReceived } = this.wms.getState();
    let moved = false;
    for (const t of this.mine()) {
      if (t.from === this.center.id && t.status === 'RESERVED') {
        for (const box of t.boxes) {
          if (box.loaded || orderStatus[box.id] !== 'SHIPPED') continue;
          this.link.loadBox(t.id, box.id);
          moved = true;
        }
      }
      if (t.to === this.center.id && t.status === 'ARRIVED') {
        for (const [sku, units] of Object.entries(asnReceived[t.id] ?? {})) {
          const boxes = t.boxes.filter((b) => b.sku === sku).slice(0, Math.floor(units / BOX_UNITS));
          for (const box of boxes) {
            if (box.unloaded) continue;
            this.link.unloadBox(t.id, box.id);
            moved = true;
          }
        }
      }
    }
    if (moved) this.options.save?.();
  }

  private parcelTruck(): DockedTruck | null {
    const drive = this.parcel && driveOf(this.parcel.at, this.parcel.left, this.now());
    return drive && { dock: PARCEL_DOCK, direction: 'out', transfer: null, ...drive };
  }

  private moveParcelTruck(): void {
    const t = this.now();
    if (this.parcel && !this.parcelTruck()) this.parcel = null;
    if (!this.parcelWanted) {
      if (this.parcelTruckReady()) this.parcel!.left = t;
    } else if (!this.parcel && !this.mine().some((x) => truckOf(x, this.center.id, t)?.dock === PARCEL_DOCK)) {
      this.parcel = { at: t + TRUCK_ARRIVE, left: null };
    }
  }

  /** First come, first served; trucks without a free dock wait outside. */
  private assignDocks(): void {
    const t = this.now();
    const transfers = this.mine();
    const busy = new Set(transfers.flatMap((x) => truckOf(x, this.center.id, t)?.dock ?? []));
    if (this.parcelWanted || this.parcel) busy.add(PARCEL_DOCK);
    const give = (transfer: Transfer, side: Direction) => {
      const dock = DOCK_IDS[side].find((d) => !busy.has(d));
      if (!dock) return;
      busy.add(dock);
      this.link.assignDock(transfer.id, side, dock, t + TRUCK_ARRIVE);
    };
    for (const x of transfers) {
      if (x.from === this.center.id && x.status === 'RESERVED' && !x.outDock) give(x, 'out');
      if (x.to === this.center.id && x.status === 'ARRIVED' && !x.inDock) give(x, 'in');
    }
  }

  /** Link → WMS: which docks have a truck, cartons to receive, boxes to pick. */
  private openWork(transfers: Transfer[]): void {
    const now = this.now();
    const wms = this.wms.getState();
    const docked = transfers.flatMap((t) => truckOf(t, this.center.id, now) ?? []).filter((v) => v.phase === 'docked');
    wms.setDocks({ ...Object.fromEntries(docked.map((v) => [v.dock, v.transfer.id])), ...(this.parcelTruckReady() && { [PARCEL_DOCK]: 'PARCEL' }) });

    for (const { direction, transfer: t, dock } of docked) {
      if (direction !== 'in' || wms.asns.some((a) => a.asnNumber === t.id)) continue;
      const expected: Record<string, number> = {};
      const received: Record<string, number> = {};
      for (const b of t.boxes) {
        expected[b.sku] = (expected[b.sku] ?? 0) + BOX_UNITS;
        if (b.unloaded) received[b.sku] = (received[b.sku] ?? 0) + BOX_UNITS;
      }
      wms.addAsn(
        {
          asnNumber: t.id,
          supplierCode: placeName(t.from),
          dock,
          status: 'ARRIVED',
          expectedAt: new Date((t.arrivesAt ?? now) * 1000).toISOString(),
          items: Object.entries(expected).map(([sku, expectedQuantity]) => ({ sku, expectedQuantity })),
        },
        received,
      );
    }

    // Picking may start while the truck is still backing up.
    const known = new Set(wms.orders.map((o) => o.orderNumber));
    const orders = transfers
      .filter((t) => t.from === this.center.id && t.status === 'RESERVED' && t.outDock)
      .flatMap((t) =>
        t.boxes
          .filter((b) => !b.loaded && !known.has(b.id))
          .map((b) => ({ orderNumber: b.id, status: 'PENDING', priority: 1, items: [{ sku: b.sku, quantity: BOX_UNITS }], transfer: { id: t.id, dock: t.outDock!, to: placeName(t.to) } })),
      );
    if (orders.length) wms.addOrders(orders);
  }

  private announce(transfers: Transfer[]): void {
    const now = this.now();
    const once = (key: string, message: string, tone: 'info' | 'success') => {
      if (this.announced.has(key)) return;
      this.announced.add(key);
      this.options.notify?.(message, tone);
    };
    for (const t of transfers) {
      const truck = truckOf(t, this.center.id, now);
      if (truck?.phase === 'arriving') {
        if (truck.direction === 'out') once(`${t.id}-out`, `${truck.dock}에 ${placeName(t.to)}행 트럭이 들어와요 · ${t.boxes.length}박스 상차`, 'info');
        else once(`${t.id}-in`, `${truck.dock}에 ${placeName(t.from)} 트럭이 도착해요 · ${t.boxes.length}박스 하차`, 'info');
      }
      if (t.from === this.center.id && t.departedAt !== null) once(`${t.id}-left`, `${t.id} 상차 완료 · 트럭이 ${placeName(t.to)}로 출발했어요.`, 'success');
      if (t.to === this.center.id && t.completedAt !== null) once(`${t.id}-done`, `${t.id} 하차 완료 · ${placeName(t.from)} 트럭이 떠나요.`, 'success');
    }
  }
}
