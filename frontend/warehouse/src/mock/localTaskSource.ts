/**
 * The NPCs' work scheduler:
 * it reserves work from the local WMS queues, turns it into step-by-step TaskPlans (wms/plans.ts) and
 * forwards finished work to the local WMS. Rest seats, patrols and stations are handled here too.
 */
import type { WmsCommand } from '../domain/events';
import { makeEvent } from '../domain/events';
import type { NpcJob, Order } from '../domain/types';
import type { NpcProfile, TaskPlan, TaskSource, TaskStep } from '../game/npc/types';
import type { Vec2 } from '../game/world/geometry';
import { PACK_STATIONS, REST_SEATS, SPOTS } from '../game/world/layout';
import { SLOTS, SLOT_BY_CODE, type SlotDef } from '../game/world/racks';
import { packingPlan, pickingPlan, putawayPlan, receivingPlan, shippingPlan } from '../wms/plans';
import type { LocalWms, LocalWmsState } from './localWms';

let planSeq = 0;
const planId = (prefix: string) => `${prefix}-${String(++planSeq).padStart(5, '0')}`;

/** Units promised to transfer boxes, per location. */
function promisedAt(allocations: LocalWmsState['boxAllocations']): Record<string, number> {
  const promised: Record<string, number> = {};
  for (const a of Object.values(allocations)) promised[a.location] = (promised[a.location] ?? 0) + a.quantity;
  return promised;
}

export class LocalTaskSource implements TaskSource {
  private seatsTaken = new Map<string, string>();
  private locationsReserved = new Set<string>();
  private stationOf = new Map<string, string>();
  private receivingTableOf = new Map<string, number>();

  constructor(
    private readonly wms: LocalWms,
    private readonly random: () => number = Math.random,
  ) {}

  /** Each packing NPC owns a station (its home); returns the station spot used as the NPC home. */
  assignStation(npcCode: string): Vec2 {
    const index = this.stationOf.size % PACK_STATIONS.length;
    const station = PACK_STATIONS[index];
    this.stationOf.set(npcCode, station.id);
    return SPOTS.packStations[station.id];
  }

  /** Packing station an NPC owns (packing NPCs work at their home station). */
  stationFor(npcCode: string): string {
    return this.stationOf.get(npcCode) ?? PACK_STATIONS[0].id;
  }

  /** Receiving table an NPC uses (spread over the tables in arrival order). */
  receivingTableFor(npcCode: string): (typeof SPOTS.receivingTables)[number] {
    if (!this.receivingTableOf.has(npcCode)) this.receivingTableOf.set(npcCode, this.receivingTableOf.size % SPOTS.receivingTables.length);
    return SPOTS.receivingTables[this.receivingTableOf.get(npcCode) ?? 0];
  }

  /** Manager patrol: no WMS work involved. */
  requestPatrol(npc: NpcProfile): TaskPlan {
    return this.patrolPlan(npc);
  }

  requestTask(npc: NpcProfile, at: Vec2): TaskPlan | null {
    switch (npc.job) {
      case 'RECEIVING':
        return this.receivingPlan(npc);
      case 'PUTAWAY':
      case 'FORKLIFT':
        return this.putawayPlan(npc, at);
      case 'PICKING':
        return this.pickingPlan(npc);
      case 'PACKING':
        return this.packingPlan(npc);
      case 'SHIPPING':
        return this.shippingPlan(npc);
      case 'MANAGER':
        return this.patrolPlan(npc);
    }
  }

  requestRest(npc: NpcProfile): TaskPlan | null {
    const free = REST_SEATS.filter((s) => !this.seatsTaken.has(s.id));
    if (free.length === 0) return null;
    const seat = free[Math.floor(this.random() * free.length)];
    this.seatsTaken.set(seat.id, npc.code);
    return {
      id: planId('REST'),
      type: 'REST',
      title: '휴게실에서 휴식',
      release: () => this.seatsTaken.delete(seat.id),
      steps: [
        { kind: 'move', to: seat.approach, label: '휴게실로 이동' },
        { kind: 'sit', seat: seat.seat, approach: seat.approach, face: seat.face, duration: 8 + this.random() * 8, label: '휴식 중' },
      ],
    };
  }

  report(command: WmsCommand, npc: NpcProfile): void {
    this.wms.getState().apply(command, npc.code);
  }

  taskStarted(npc: NpcProfile, plan: TaskPlan): void {
    if (plan.type === 'RETURN' || plan.type === 'REST') return;
    this.wms.getState().recordEvent(makeEvent('npc.task.assigned', npc.code, { taskId: plan.id, taskType: plan.type, title: plan.title }));
  }

  taskCompleted(npc: NpcProfile, plan: TaskPlan): void {
    if (plan.type === 'RETURN' || plan.type === 'REST') return;
    this.wms.getState().recordEvent(makeEvent('npc.task.completed', npc.code, { taskId: plan.id, taskType: plan.type }));
  }

  // ------------------------------------------------------------------ plans per job

  private productName(sku: string): string {
    return this.wms.getState().products[sku]?.name ?? sku;
  }

  private receivingPlan(npc: NpcProfile): TaskPlan | null {
    const wms = this.wms.getState();
    const carton = wms.reserveInboundCarton(npc.code);
    if (!carton) return null;
    return {
      id: planId('RCV'),
      ...receivingPlan(npc, carton, this.productName(carton.sku), this.receivingTableFor(npc.code)),
      release: () => this.wms.getState().releaseInbound(carton.cartonId),
    };
  }

  /**
   * Directed putaway for a worker on foot (levels 1–2, upper levels need the forklift): reserves the
   * location so nobody else plans into it. Release it with releaseLocation when the work ends.
   */
  reservePutawayLocation(sku: string, quantity: number): SlotDef | null {
    const slot = this.chooseLocation(sku, quantity, 'PUTAWAY');
    if (slot) this.locationsReserved.add(slot.code);
    return slot;
  }

  releaseLocation(code: string): void {
    this.locationsReserved.delete(code);
  }

  /** Pick face holding at least `quantity` of the SKU (the fullest one). */
  findPickFace(sku: string, quantity: number): SlotDef | null {
    return this.pickFace(sku, quantity);
  }

  /**
   * Rack location for a transfer box (promised to it until picked): levels 1–2 first, then the
   * location that empties soonest.
   */
  allocateBox(order: Order): SlotDef | null {
    const { inventory, boxAllocations } = this.wms.getState();
    const { sku, quantity } = order.items[0];
    const promised = promisedAt(boxAllocations);
    const candidates = Object.values(inventory).flatMap((r) => {
      const slot = SLOT_BY_CODE.get(r.locationCode);
      const free = r.quantity - (promised[r.locationCode] ?? 0);
      return slot?.kind === 'STORAGE' && r.sku === sku && free >= quantity ? [{ slot, free }] : [];
    });
    candidates.sort((a, b) => Number(a.slot.level > 2) - Number(b.slot.level > 2) || a.free - b.free);
    const slot = candidates[0]?.slot ?? null;
    if (slot) this.wms.getState().allocateBox(order.orderNumber, slot.code, quantity);
    return slot;
  }

  /**
   * Where a line of a real order is picked: pick shelves, then levels 1–2, then the upper levels; the
   * fullest place first. The ledger set the units aside, so there is always a place, even if the racks on
   * screen hold too few.
   */
  shipmentSlot(sku: string, quantity: number): SlotDef {
    const { inventory, boxAllocations } = this.wms.getState();
    const promised = promisedAt(boxAllocations);
    const places = Object.values(inventory).flatMap((r) => {
      const slot = SLOT_BY_CODE.get(r.locationCode);
      const free = r.quantity - (promised[r.locationCode] ?? 0);
      return slot && r.sku === sku && free > 0 ? [{ slot, free, rank: slot.kind === 'PICK' ? 0 : slot.level <= 2 ? 1 : 2 }] : [];
    });
    places.sort((a, b) => b.free - a.free);
    const enough = places.filter((p) => p.free >= quantity).sort((a, b) => a.rank - b.rank);
    return (enough[0] ?? places[0])?.slot ?? SLOTS.find((s) => s.kind === 'PICK')!;
  }

  /** A packing station no packing NPC calls home (the last one when all are taken). */
  freePackStation(): string {
    const owned = new Set(this.stationOf.values());
    return (PACK_STATIONS.find((s) => !owned.has(s.id)) ?? PACK_STATIONS[PACK_STATIONS.length - 1]).id;
  }

  /** Empty or same-SKU location with room; PUTAWAY uses levels 1–2, FORKLIFT the upper levels. */
  private chooseLocation(sku: string, quantity: number, job: NpcJob): SlotDef | null {
    const wms = this.wms.getState();
    const levels = job === 'FORKLIFT' ? [3, 4, 5] : [1, 2];
    const candidates: { slot: SlotDef; score: number }[] = [];
    for (const slot of SLOT_BY_CODE.values()) {
      if (slot.kind !== 'STORAGE' || !levels.includes(slot.level) || this.locationsReserved.has(slot.code)) continue;
      const record = wms.inventory[slot.code];
      const qty = record?.quantity ?? 0;
      if (record && qty > 0 && record.sku !== sku) continue;
      if (qty + quantity > 60) continue;
      // Prefer consolidating the same SKU, then emptier locations, with some randomness.
      const score = (record?.sku === sku && qty > 0 ? -50 : 0) + qty + this.random() * 30;
      candidates.push({ slot, score });
    }
    candidates.sort((a, b) => a.score - b.score);
    return candidates[0]?.slot ?? null;
  }

  private putawayPlan(npc: NpcProfile, at: Vec2): TaskPlan | null {
    const wms = this.wms.getState();
    const carton = wms.reservePutawayCarton(npc.code);
    if (!carton) return null;
    const slot = this.chooseLocation(carton.sku, carton.quantity, npc.job);
    if (!slot) {
      wms.releasePutaway(carton.id);
      return null;
    }
    this.locationsReserved.add(slot.code);
    return {
      id: planId('PUT'),
      ...putawayPlan(npc, { cartonId: carton.id, sku: carton.sku, quantity: carton.quantity }, slot, at, this.productName(carton.sku)),
      release: () => {
        this.locationsReserved.delete(slot.code);
        this.wms.getState().releasePutaway(carton.id);
      },
    };
  }

  private pickFace(sku: string, quantity: number): SlotDef | null {
    const wms = this.wms.getState();
    let best: { slot: SlotDef; qty: number } | null = null;
    for (const record of Object.values(wms.inventory)) {
      if (record.sku !== sku || !record.locationCode.startsWith('P') || record.quantity < quantity) continue;
      const slot = SLOT_BY_CODE.get(record.locationCode);
      if (slot && (!best || record.quantity > best.qty)) best = { slot, qty: record.quantity };
    }
    return best?.slot ?? null;
  }

  private pickingPlan(npc: NpcProfile): TaskPlan | null {
    const wms = this.wms.getState();
    const order = wms.reserveOrder(npc.code);
    if (!order) return null;
    const boxSlot = order.transfer ? this.allocateBox(order) : null;
    if (order.transfer && !boxSlot) {
      wms.releaseOrder(order.orderNumber);
      return null;
    }
    const lines = order.items
      .map((item) => ({ ...item, slot: boxSlot ?? (order.shipment ? this.shipmentSlot(item.sku, item.quantity) : this.pickFace(item.sku, item.quantity)) }))
      .filter((l): l is typeof l & { slot: SlotDef } => l.slot !== null);
    if (lines.length === 0) {
      // No pick-face stock for any line: PRD §8.3 BACKORDER.
      wms.backorder(order.orderNumber);
      return null;
    }
    return {
      id: planId('PIK'),
      ...pickingPlan(npc, order.orderNumber, lines, (sku) => this.productName(sku)),
      release: () => this.wms.getState().releaseOrder(order.orderNumber),
      ...this.shipmentOf(order.orderNumber),
    };
  }

  private packingPlan(npc: NpcProfile): TaskPlan | null {
    const tote = this.wms.getState().reservePackTote(npc.code);
    if (!tote) return null;
    return {
      id: planId('PAK'),
      ...packingPlan(npc, tote.orderNumber, this.stationFor(npc.code)),
      release: () => this.wms.getState().releasePackTote(tote.orderNumber),
      // Given up with the tote in hand: a real order goes back to PACK-IN.
      ...this.shipmentOf(tote.orderNumber, () => this.wms.getState().returnPackTote(tote.orderNumber)),
    };
  }

  private shippingPlan(npc: NpcProfile): TaskPlan | null {
    const parcel = this.wms.getState().reserveParcel(npc.code);
    if (!parcel) return null;
    return {
      id: planId('SHP'),
      ...shippingPlan(parcel.orderNumber, parcel.dock ?? 'OUT-01'),
      release: () => this.wms.getState().releaseParcel(parcel.orderNumber),
      ...this.shipmentOf(parcel.orderNumber, () => this.wms.getState().returnParcel(parcel.orderNumber)),
    };
  }

  /** What a plan for a real order does differently. */
  private shipmentOf(orderNumber: string, release?: () => void): Pick<TaskPlan, 'release' | 'canceled'> {
    const find = () => this.wms.getState().orders.find((o) => o.orderNumber === orderNumber);
    if (!find()?.shipment) return {};
    return { ...(release && { release }), canceled: () => !find() };
  }

  private patrolPlan(npc: NpcProfile): TaskPlan {
    const stops = [...SPOTS.patrol].sort(() => this.random() - 0.5).slice(0, 3);
    const steps: TaskStep[] = [];
    for (const stop of stops) {
      steps.push({ kind: 'move', to: stop, label: '현장 순회' });
      steps.push({ kind: 'work', anim: 'scan', duration: 2.5, label: '작업 현황 점검' });
    }
    steps.push({ kind: 'move', to: SPOTS.officeMonitor, label: '사무실 복귀' });
    steps.push({ kind: 'work', anim: 'inspect', duration: 4, face: SPOTS.officeMonitor.face, label: '관제 모니터 확인' });
    return { id: planId('PTL'), type: 'PATROL', title: `${npc.name} 관리자 현장 순회`, steps };
  }
}
