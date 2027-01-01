/** Where the player's work comes from and where its confirmations go: the in-browser WMS. */
import type { WmsCommand } from '../domain/events';
import type { LocalTaskSource } from '../mock/localTaskSource';
import type { LocalWms } from '../mock/localWms';
import type { Maybe } from './maybe';

export interface Refusal {
  code: string;
  message: string;
}

export interface ReceivingUnit {
  task?: string;
  cartonId: string;
  asnNumber: string;
  dock: string;
  sku: string;
  quantity: number;
}

export interface PutawayUnit {
  task?: string;
  cartonId: string;
  sku: string;
  quantity: number;
  /** Directed location. */
  location: string;
}

export interface PickingUnit {
  task?: string;
  orderNumber: string;
  lines: { sku: string; quantity: number; location: string }[];
}

export interface PackingUnit {
  task?: string;
  orderNumber: string;
}

export interface ShippingUnit {
  task?: string;
  orderNumber: string;
  dock: string;
}

export type Claimed<U> = { unit: U } | { refusal: string };

/** The work the player holds when giving it back. */
export type HeldWork =
  | { type: 'INBOUND_RECEIVE'; unit: ReceivingUnit }
  | { type: 'PUTAWAY'; unit: PutawayUnit }
  | { type: 'PICKING'; unit: PickingUnit }
  | { type: 'PACKING'; unit: PackingUnit }
  | { type: 'SHIPPING'; unit: ShippingUnit };

export interface PlayerWorkPort {
  claimReceiving(dock: string): Maybe<Claimed<ReceivingUnit>>;
  /** Takes the carton from the stage pallet (includes the pick-up confirmation). */
  claimPutaway(): Maybe<Claimed<PutawayUnit>>;
  claimPicking(): Maybe<Claimed<PickingUnit>>;
  /** Takes a tote at PACK-IN (includes the pick-up confirmation). */
  claimPacking(): Maybe<Claimed<PackingUnit>>;
  /** Takes a parcel at the end of the dock's chute (includes the pick-up confirmation). */
  claimShipping(dock: string): Maybe<Claimed<ShippingUnit>>;
  /** One confirmation step. Resolves null when accepted. */
  report(task: string | undefined, command: WmsCommand): Maybe<Refusal | null>;
  /** Gives held work back to its queue. */
  release(work: HeldWork): void;
  /** Packing station suggested to the player (one no packing NPC calls home). */
  packStation(): string;
}

export class LocalPlayerPort implements PlayerWorkPort {
  constructor(
    private readonly wms: LocalWms,
    private readonly planner: LocalTaskSource,
    private readonly actor: string,
  ) {}

  claimReceiving(dock: string): Claimed<ReceivingUnit> {
    const carton = this.wms.getState().reserveInboundCarton(this.actor, dock);
    if (!carton) return { refusal: '지금 내릴 입고 박스가 없어요.' };
    return { unit: { cartonId: carton.cartonId, asnNumber: carton.asnNumber, dock: carton.dock, sku: carton.sku, quantity: carton.quantity } };
  }

  claimPutaway(): Claimed<PutawayUnit> {
    const wms = this.wms.getState();
    const carton = wms.reservePutawayCarton(this.actor);
    if (!carton) return { refusal: '다른 작업자가 먼저 박스를 가져갔어요.' };
    const slot = this.planner.reservePutawayLocation(carton.sku, carton.quantity);
    if (!slot) {
      wms.releasePutaway(carton.id);
      return { refusal: '적치할 빈 로케이션(1–2층)이 없어요.' };
    }
    wms.apply({ type: 'PUTAWAY_PICKED_UP', cartonId: carton.id }, this.actor);
    return { unit: { cartonId: carton.id, sku: carton.sku, quantity: carton.quantity, location: slot.code } };
  }

  claimPicking(): Claimed<PickingUnit> {
    const wms = this.wms.getState();
    const order = wms.reserveOrder(this.actor, 'player');
    if (!order) return { refusal: '피킹할 주문이 없어요.' };
    if (order.transfer) {
      const slot = this.planner.allocateBox(order);
      if (!slot) {
        wms.releaseOrder(order.orderNumber);
        return { refusal: `${order.orderNumber} · 보관 랙에 꺼낼 박스가 없어요. 적치가 끝나면 다시 시도하세요.` };
      }
      return { unit: { orderNumber: order.orderNumber, lines: [{ ...order.items[0], location: slot.code }] } };
    }
    const lines = order.items.flatMap((item) => {
      const slot = this.planner.findPickFace(item.sku, item.quantity);
      return slot ? [{ sku: item.sku, quantity: item.quantity, location: slot.code }] : [];
    });
    if (lines.length === 0) {
      wms.backorder(order.orderNumber);
      return { refusal: `${order.orderNumber}은(는) 피킹 선반 재고가 없어 BACKORDER 처리됐어요. 다시 시도하세요.` };
    }
    return { unit: { orderNumber: order.orderNumber, lines } };
  }

  claimPacking(): Claimed<PackingUnit> {
    const wms = this.wms.getState();
    const tote = wms.reservePackTote(this.actor, 'player');
    if (!tote) return { refusal: '다른 작업자가 먼저 토트를 가져갔어요.' };
    wms.apply({ type: 'PACK_TOTE_TAKEN', orderNumber: tote.orderNumber }, this.actor);
    return { unit: { orderNumber: tote.orderNumber } };
  }

  claimShipping(dock: string): Claimed<ShippingUnit> {
    const wms = this.wms.getState();
    const parcel = wms.reserveParcel(this.actor, dock, 'player');
    if (!parcel) return { refusal: '다른 작업자가 먼저 택배를 가져갔어요.' };
    wms.apply({ type: 'SHIP_PARCEL_TAKEN', orderNumber: parcel.orderNumber, dock }, this.actor);
    return { unit: { orderNumber: parcel.orderNumber, dock } };
  }

  report(_task: string | undefined, command: WmsCommand): null {
    this.wms.getState().apply(command, this.actor);
    if (command.type === 'PUTAWAY_COMPLETED') this.planner.releaseLocation(command.locationCode);
    return null;
  }

  release(work: HeldWork): void {
    const wms = this.wms.getState();
    switch (work.type) {
      case 'INBOUND_RECEIVE':
        wms.releaseInbound(work.unit.cartonId);
        break;
      case 'PUTAWAY':
        wms.returnPutawayCarton(work.unit.cartonId);
        this.planner.releaseLocation(work.unit.location);
        break;
      case 'PICKING':
        wms.releaseOrder(work.unit.orderNumber);
        break;
      case 'PACKING':
        wms.returnPackTote(work.unit.orderNumber);
        break;
      case 'SHIPPING':
        wms.returnParcel(work.unit.orderNumber);
        break;
    }
  }

  packStation(): string {
    return this.planner.freePackStation();
  }
}
