/**
 * Step-by-step NPC work plans for one unit of WMS work (reserved by mock/localTaskSource.ts).
 */
import type { NpcProfile, TaskPlan, TaskStep } from '../game/npc/types';
import { dist, type Vec2 } from '../game/world/geometry';
import { SPOTS } from '../game/world/layout';
import type { SlotDef } from '../game/world/racks';

export type PlanBody = Pick<TaskPlan, 'type' | 'title' | 'steps'>;
type Spot = (typeof SPOTS.receivingTables)[number];

export interface CartonUnit {
  cartonId: string;
  asnNumber: string;
  dock: string;
  sku: string;
  quantity: number;
}

export interface PickUnitLine {
  sku: string;
  quantity: number;
  slot: SlotDef;
}

/** The rack side closer to `at`. */
export const closerApproach = (slot: SlotDef, at: Vec2): Vec2 => (dist(slot.approaches[0], at) < dist(slot.approaches[1], at) ? slot.approaches[0] : slot.approaches[1]);

/** Nearest-neighbour pick route starting at the cart parking, using the closer aisle side. */
export function pickRoute<T extends { slot: SlotDef }>(lines: T[], from: Vec2 = SPOTS.pickCartPickup): T[] {
  const route: T[] = [];
  let at = from;
  const pending = [...lines];
  while (pending.length) {
    pending.sort((a, b) => dist(closerApproach(a.slot, at), at) - dist(closerApproach(b.slot, at), at));
    const line = pending.shift()!;
    route.push(line);
    at = closerApproach(line.slot, at);
  }
  return route;
}

export function receivingPlan(npc: NpcProfile, carton: CartonUnit, name: string, table: Spot): PlanBody {
  const pallet = SPOTS.inboundPallet[carton.dock] ?? Object.values(SPOTS.inboundPallet)[0];
  return {
    type: 'INBOUND_RECEIVE',
    title: `${carton.asnNumber} 입고 검수`,
    steps: [
      { kind: 'move', to: pallet, label: `입고 도크 ${carton.dock}로 이동` },
      { kind: 'work', anim: 'scan', duration: 2.2, face: pallet.face, label: `${name} 바코드 스캔` },
      { kind: 'work', anim: 'pick', duration: 1.3, face: pallet.face, label: '박스 들기', carry: 'box' },
      { kind: 'move', to: table, label: '입고 검수대로 운반' },
      { kind: 'work', anim: 'inspect', duration: 3.5, face: table.face, label: `${name} ${carton.quantity}개 수량 검수`, delayChance: npc.restTendency * 0.5 },
      { kind: 'move', to: SPOTS.inboundConveyorDrop, label: '입고 컨베이어로 이동' },
      {
        kind: 'work',
        anim: 'pick',
        duration: 1.2,
        face: SPOTS.inboundConveyorDrop.face,
        label: '컨베이어에 적재',
        carry: null,
        command: { type: 'INBOUND_RECEIVED', asnNumber: carton.asnNumber, sku: carton.sku, quantity: carton.quantity, cartonId: carton.cartonId },
      },
    ],
  };
}

export function putawayPlan(npc: NpcProfile, carton: { cartonId: string; sku: string; quantity: number }, slot: SlotDef, at: Vec2, name: string): PlanBody {
  const approach = closerApproach(slot, at);
  const face = { x: slot.x, z: slot.z };
  const upper = npc.job === 'FORKLIFT';
  return {
    type: 'PUTAWAY',
    title: `${slot.code} 적치`,
    steps: [
      { kind: 'move', to: SPOTS.putawayStagePickup, label: '적치 대기 팔레트로 이동' },
      {
        kind: 'work',
        anim: 'pick',
        duration: 1.4,
        face: SPOTS.putawayStagePickup.face,
        label: `${name} 박스 들기`,
        carry: 'box',
        command: { type: 'PUTAWAY_PICKED_UP', cartonId: carton.cartonId },
      },
      { kind: 'move', to: approach, label: `${slot.code}로 이동` },
      { kind: 'work', anim: 'scan', duration: 1.2, face, label: `로케이션 ${slot.code} 스캔` },
      {
        kind: 'work',
        anim: upper ? 'scan' : 'pick',
        duration: upper ? 3.2 : 2.0,
        face,
        label: upper ? `${name} 상단 적치 (지게차)` : `${name} ${carton.quantity}개 적치`,
        carry: null,
        delayChance: npc.restTendency * 0.4,
        command: { type: 'PUTAWAY_COMPLETED', cartonId: carton.cartonId, locationCode: slot.code, sku: carton.sku, quantity: carton.quantity },
      },
    ],
  };
}

/** Cart pickup spot of an order: spread over the carts so pickers don't queue at one spot. */
function cartSpotFor(orderNumber: string) {
  let h = 0;
  for (let i = 0; i < orderNumber.length; i += 1) h = (h * 31 + orderNumber.charCodeAt(i)) >>> 0;
  return SPOTS.pickCartPickups[h % SPOTS.pickCartPickups.length];
}

export function pickingPlan(npc: NpcProfile, orderNumber: string, lines: PickUnitLine[], nameOf: (sku: string) => string): PlanBody {
  const cart = cartSpotFor(orderNumber);
  const steps: TaskStep[] = [
    { kind: 'move', to: cart, label: '피킹 카트 가져오기' },
    { kind: 'work', anim: 'pick', duration: 1.0, face: cart.face, label: '카트 연결', carry: 'cart' },
  ];
  let at: Vec2 = cart;
  for (const line of pickRoute(lines, cart)) {
    const approach = closerApproach(line.slot, at);
    at = approach;
    steps.push({ kind: 'move', to: approach, label: `${line.slot.code}로 이동` });
    steps.push({
      kind: 'work',
      anim: 'pick',
      duration: Math.min(4, 1.0 + 0.6 * line.quantity),
      face: { x: line.slot.x, z: line.slot.z },
      label: `${nameOf(line.sku)} ${line.quantity}개 피킹`,
      delayChance: npc.restTendency * 0.3,
      command: { type: 'PICK_CONFIRMED', orderNumber, locationCode: line.slot.code, sku: line.sku, quantity: line.quantity },
    });
  }
  steps.push(
    { kind: 'move', to: SPOTS.packIn, label: '포장 구역 PACK-IN으로 이동' },
    { kind: 'work', anim: 'pick', duration: 1.3, face: SPOTS.packIn.face, label: '피킹 토트 하차', command: { type: 'PICKING_COMPLETED', orderNumber } },
    { kind: 'move', to: cart, label: '피킹 카트 반납' },
    { kind: 'work', anim: 'pick', duration: 0.8, face: cart.face, label: '카트 정리', carry: null },
  );
  return { type: 'PICKING', title: `${orderNumber} 피킹 (${lines.length}개 로케이션)`, steps };
}

export function packingPlan(npc: NpcProfile, orderNumber: string, stationId: string): PlanBody {
  const station = SPOTS.packStations[stationId];
  return {
    type: 'PACKING',
    title: `${orderNumber} 포장 (${stationId})`,
    steps: [
      { kind: 'move', to: SPOTS.packIn, label: 'PACK-IN 토트 가져오기' },
      { kind: 'work', anim: 'pick', duration: 1.1, face: SPOTS.packIn.face, label: `${orderNumber} 토트 집기`, carry: 'tote', command: { type: 'PACK_TOTE_TAKEN', orderNumber } },
      { kind: 'move', to: station, label: `${stationId} 작업대로 이동` },
      { kind: 'work', anim: 'inspect', duration: 2.4, face: station.face, label: '주문 내역과 상품 대조 검수', carry: null },
      { kind: 'work', anim: 'pack', duration: 4.2, face: station.face, label: '박스 포장 · 테이핑', delayChance: npc.restTendency * 0.6 },
      { kind: 'work', anim: 'scan', duration: 1.3, face: station.face, label: '송장 출력 · 부착', command: { type: 'PACKING_COMPLETED', orderNumber, station: stationId } },
    ],
  };
}

export function shippingPlan(orderNumber: string, dock: string): PlanBody {
  return {
    type: 'SHIPPING',
    title: `${orderNumber} 출고 (${dock})`,
    steps: [
      { kind: 'move', to: SPOTS.chuteEnd[dock], label: `${dock} 분류 라인으로 이동` },
      { kind: 'work', anim: 'pick', duration: 1.1, face: SPOTS.chuteEnd[dock].face, label: `${orderNumber} 택배 집기`, carry: 'parcel', command: { type: 'SHIP_PARCEL_TAKEN', orderNumber, dock } },
      { kind: 'move', to: SPOTS.outboundPallet[dock], label: '출고 팔레트로 운반' },
      { kind: 'work', anim: 'pick', duration: 1.2, face: SPOTS.outboundPallet[dock].face, label: '팔레트 적재', carry: null },
      { kind: 'move', to: SPOTS.truckDoor[dock], label: '상차 도크로 이동' },
      { kind: 'work', anim: 'scan', duration: 1.5, face: SPOTS.truckDoor[dock].face, label: `${dock} 출고 확정 스캔`, command: { type: 'SHIPPING_COMPLETED', orderNumber, dock } },
    ],
  };
}
