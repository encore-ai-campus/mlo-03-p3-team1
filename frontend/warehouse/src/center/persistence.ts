/** Keeps a center's work queues between visits (connected mode only). Its stock comes from the ledger (liveStock.ts). */
import type { LocalWms, LocalWmsState } from '../mock/localWms';
import type { KeyValueStore, Transfer } from './link';
import type { UnconfirmedRequest } from './liveStock';

const FIELDS = ['inventory', 'asns', 'asnReceived', 'orders', 'orderStatus', 'putawayQueue', 'packQueue', 'shipQueue', 'counters', 'shippedByDock'] as const;
type SavedCenter = Pick<LocalWmsState, (typeof FIELDS)[number]>;

export const centerKey = (centerId: string) => `vw.center.v2.${centerId}`;

/** Kept when the trucks are reset: the ledger may hold these requests all the same. */
const unconfirmedKey = (centerId: string) => `vw.unconfirmed.v1.${centerId}`;

export function saveUnconfirmed(storage: KeyValueStore, centerId: string, requests: UnconfirmedRequest[]): void {
  try {
    storage.setItem(unconfirmedKey(centerId), JSON.stringify(requests));
  } catch (err) {
    console.warn('[center] could not save the unconfirmed requests', err); // still shown until a reload
  }
}

/** The movements have to be read again before one can be confirmed. */
export function loadUnconfirmed(storage: KeyValueStore, centerId: string): UnconfirmedRequest[] {
  try {
    const saved = JSON.parse(storage.getItem(unconfirmedKey(centerId)) ?? '[]') as UnconfirmedRequest[];
    return saved.filter((r) => Number.isFinite(r.id) && Number.isFinite(r.line.boxes)).map((r) => ({ ...r, checkable: false }));
  } catch {
    return [];
  }
}

export function saveCenter(storage: KeyValueStore, centerId: string, wms: LocalWms): void {
  const state = wms.getState();
  storage.setItem(centerKey(centerId), JSON.stringify(Object.fromEntries(FIELDS.map((f) => [f, state[f]]))));
}

/**
 * Restores the saved state into a freshly loaded WMS. Workers start with empty hands, so whatever was
 * being carried goes back to its queue. Work of transfers the network no longer knows is dropped.
 */
export function restoreCenter(storage: KeyValueStore, centerId: string, wms: LocalWms, transfers: Transfer[], now: number): void {
  let saved: SavedCenter;
  try {
    saved = JSON.parse(storage.getItem(centerKey(centerId)) ?? 'null') as SavedCenter;
    if (!saved || FIELDS.some((f) => saved[f] === undefined)) return;
  } catch {
    return;
  }
  const known = new Set(transfers.map((t) => t.id));
  const orders = saved.orders.filter((o) => o.transfer && known.has(o.transfer.id));
  const numbers = new Set(orders.map((o) => o.orderNumber));
  const orderStatus: Record<string, string> = {};
  const picked: string[] = [];
  for (const { orderNumber } of orders) {
    const status = saved.orderStatus[orderNumber] ?? 'PENDING';
    if (status === 'PICKING') picked.push(orderNumber);
    orderStatus[orderNumber] = status === 'ALLOCATED' ? 'PENDING' : status === 'PICKING' || status === 'PACKING' ? 'PICKED' : status;
  }
  const waiting = { availableAt: now, reservedBy: null };
  const started = orders.filter((o) => orderStatus[o.orderNumber] !== 'PENDING');
  wms.setState({
    inventory: saved.inventory,
    asns: saved.asns.filter((a) => known.has(a.asnNumber)),
    asnReceived: saved.asnReceived,
    orders: [...started, ...orders.filter((o) => orderStatus[o.orderNumber] === 'PENDING')],
    orderCursor: started.length,
    orderStatus,
    putawayQueue: saved.putawayQueue.map((c) => ({ ...c, ...waiting, takenAt: null })),
    packQueue: [...saved.packQueue.filter((e) => numbers.has(e.orderNumber)).map((e) => ({ ...e, ...waiting, taken: false })), ...picked.map((orderNumber) => ({ orderNumber, ...waiting, taken: false }))],
    shipQueue: saved.shipQueue.filter((e) => numbers.has(e.orderNumber)).map((e) => ({ ...e, ...waiting, taken: false })),
    counters: saved.counters,
    shippedByDock: saved.shippedByDock,
  });
}
