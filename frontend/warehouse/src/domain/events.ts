/**
 * Business commands produced when a worker (player or NPC) finishes a unit of warehouse work,
 * and the domain-event envelope described in PRD §9.4.
 *
 * The local WMS (src/mock) applies these commands and the 3D scene renders the result.
 */

export type WmsCommand =
  | { type: 'INBOUND_RECEIVED'; asnNumber: string; sku: string; quantity: number; cartonId: string }
  | { type: 'PUTAWAY_PICKED_UP'; cartonId: string }
  | { type: 'PUTAWAY_COMPLETED'; cartonId: string; locationCode: string; sku: string; quantity: number }
  | { type: 'PICK_CONFIRMED'; orderNumber: string; locationCode: string; sku: string; quantity: number }
  | { type: 'PICKING_COMPLETED'; orderNumber: string }
  | { type: 'PACK_TOTE_TAKEN'; orderNumber: string }
  | { type: 'PACKING_COMPLETED'; orderNumber: string; station: string }
  | { type: 'SHIP_PARCEL_TAKEN'; orderNumber: string; dock: string }
  | { type: 'SHIPPING_COMPLETED'; orderNumber: string; dock: string };

export type DomainEventType =
  | 'inbound.received'
  | 'inventory.updated'
  | 'putaway.completed'
  | 'picking.completed'
  | 'packing.completed'
  | 'shipping.completed'
  | 'npc.task.assigned'
  | 'npc.task.completed';

export interface DomainEvent<T = Record<string, unknown>> {
  eventId: string;
  /** The server emits more types (task.assigned, order.created, inventory.allocated…). */
  eventType: DomainEventType | (string & {});
  occurredAt: string;
  aggregateId: string;
  payload: T;
  version: number;
}

let sequence = 0;

export function makeEvent<T extends Record<string, unknown>>(
  eventType: DomainEventType,
  aggregateId: string,
  payload: T,
): DomainEvent<T> {
  sequence += 1;
  const id =
    typeof crypto !== 'undefined' && 'randomUUID' in crypto
      ? crypto.randomUUID()
      : `evt-${Date.now().toString(36)}-${sequence}`;
  return { eventId: id, eventType, occurredAt: new Date().toISOString(), aggregateId, payload, version: 1 };
}
