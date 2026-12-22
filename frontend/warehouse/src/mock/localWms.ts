/**
 * WMS state the 3D scene and the HUD render from: inventory, the work queues between zones, KPIs.
 *
 * This store IS the WMS: a local simulation that applies the WmsCommands NPCs and the player report.
 * Nothing is persisted.
 */
import { createStore } from 'zustand/vanilla';
import { makeEvent, type DomainEvent, type WmsCommand } from '../domain/events';
import type { Asn, InventoryRecord, Order, Product, WarehouseDataset } from '../domain/types';
import { CONVEYOR_SPEED, INBOUND_ROUTE, conveyorBus, outboundRoute, routeLength } from '../game/world/conveyors';

export interface Carton {
  id: string;
  asnNumber: string;
  sku: string;
  quantity: number;
  availableAt: number;
  reservedBy: string | null;
  takenAt: number | null;
  /** WMS task number (API mode). */
  task?: string;
}

export interface QueueEntry {
  orderNumber: string;
  dock?: string;
  availableAt: number;
  reservedBy: string | null;
  taken: boolean;
  /** WMS task number (API mode). */
  task?: string;
}

export interface FlowCounters {
  receivedUnits: number;
  receivedCartons: number;
  putawayCartons: number;
  putawayUnits: number;
  pickedUnits: number;
  pickedOrders: number;
  packedOrders: number;
  shippedOrders: number;
}

export interface InboundReservation {
  cartonId: string;
  asnNumber: string;
  dock: string;
  sku: string;
  quantity: number;
  reservedBy: string;
  /** WMS task number (API mode). */
  task?: string;
}

export interface LocalWmsState {
  ready: boolean;
  products: Record<string, Product>;
  inventory: Record<string, InventoryRecord>;
  inventoryVersion: number;
  asns: Asn[];
  /** Received units per ASN / SKU. */
  asnReceived: Record<string, Record<string, number>>;
  inboundReservations: InboundReservation[];
  orders: Order[];
  orderCursor: number;
  orderStatus: Record<string, string>;
  orderReservedBy: Record<string, string>;
  putawayQueue: Carton[];
  packQueue: QueueEntry[];
  shipQueue: QueueEntry[];
  counters: FlowCounters;
  shippedByDock: Record<string, number>;
  /** Connected mode: the transfer whose truck stands at each dock. null in free play (every dock always open). */
  docks: Record<string, string> | null;
  /** Rack stock promised to transfer boxes that are not picked yet, per order. */
  boxAllocations: Record<string, { location: string; quantity: number }>;
  events: DomainEvent[];
  queueVersion: number;

  /** `connected`: no seeded or generated work; it comes from the trucks (center/CenterOperations.ts). */
  load(dataset: WarehouseDataset, options?: { connected?: boolean }): void;
  setDocks(docks: Record<string, string>): void;
  addAsn(asn: Asn, received: Record<string, number>): void;
  addOrders(orders: Order[]): void;
  allocateBox(orderNumber: string, location: string, quantity: number): void;
  /** Next carton to receive; with `dock`, only ASNs arriving at that dock (a new ASN is announced if none). */
  reserveInboundCarton(npc: string, dock?: string): InboundReservation | null;
  releaseInbound(cartonId: string): void;
  reservePutawayCarton(npc: string): Carton | null;
  releasePutaway(cartonId: string): void;
  /** A worker gives up a carton it already picked up: it goes back on the putaway stage pallet. */
  returnPutawayCarton(cartonId: string): void;
  reserveOrder(npc: string): Order | null;
  releaseOrder(orderNumber: string): void;
  backorder(orderNumber: string): void;
  reservePackTote(npc: string): QueueEntry | null;
  releasePackTote(orderNumber: string): void;
  /** A taken tote goes back to PACK-IN (order back to PICKED). */
  returnPackTote(orderNumber: string): void;
  reserveParcel(npc: string, dock?: string): QueueEntry | null;
  releaseParcel(orderNumber: string): void;
  /** A taken parcel goes back to the end of its chute. */
  returnParcel(orderNumber: string): void;
  apply(command: WmsCommand, actor: string): void;
  recordEvent(event: DomainEvent): void;
}

const CARTON_UNITS = 20;
const OUT_DOCKS = ['OUT-01', 'OUT-02', 'OUT-03'];
const MAX_EVENTS = 40;

const without = <T,>(map: Record<string, T>, key: string): Record<string, T> => {
  if (!(key in map)) return map;
  const { [key]: _removed, ...rest } = map;
  return rest;
};

const emptyCounters = (): FlowCounters => ({
  receivedUnits: 0,
  receivedCartons: 0,
  putawayCartons: 0,
  putawayUnits: 0,
  pickedUnits: 0,
  pickedOrders: 0,
  packedOrders: 0,
  shippedOrders: 0,
});

export function createLocalWms(now: () => number = () => Date.now() / 1000, random: () => number = Math.random) {
  let seq = 0;
  const nextId = (prefix: string) => `${prefix}-${String(++seq).padStart(5, '0')}`;

  return createStore<LocalWmsState>()((set, get) => {
    const pushEvents = (state: LocalWmsState, events: DomainEvent[]) => [...events.reverse(), ...state.events].slice(0, MAX_EVENTS);

    /** Virtual supplier: keeps sending ASNs once the seeded ones are fully received. */
    const generateAsn = (state: LocalWmsState, dock?: string): Asn => {
      const skus = Object.keys(state.products);
      const n = state.asns.length + 1;
      const items = Array.from({ length: 2 + Math.floor(random() * 3) }, () => ({
        sku: skus[Math.floor(random() * skus.length)],
        expectedQuantity: CARTON_UNITS * (2 + Math.floor(random() * 4)),
      }));
      return {
        asnNumber: `ASN-SIM-${String(n).padStart(3, '0')}`,
        supplierCode: `SUP-00${1 + Math.floor(random() * 4)}`,
        dock: dock ?? `IN-0${1 + Math.floor(random() * 3)}`,
        status: 'ARRIVED',
        expectedAt: new Date().toISOString(),
        items,
      };
    };

    /** Virtual shopping mall: keeps creating orders once the seeded ones are allocated. */
    const generateOrder = (state: LocalWmsState): Order => {
      const pickSkus = Array.from(new Set(Object.values(state.inventory).filter((r) => r.locationCode.startsWith('P') && r.quantity > 0).map((r) => r.sku)));
      const count = 1 + Math.floor(random() * 3);
      return {
        orderNumber: `ORD-SIM-${String(state.orders.length + 1).padStart(4, '0')}`,
        status: 'PENDING',
        priority: 3,
        items: Array.from({ length: count }, () => ({ sku: pickSkus[Math.floor(random() * pickSkus.length)], quantity: 1 + Math.floor(random() * 2) })),
      };
    };

    return {
      ready: false,
      products: {},
      inventory: {},
      inventoryVersion: 0,
      asns: [],
      asnReceived: {},
      inboundReservations: [],
      orders: [],
      orderCursor: 0,
      orderStatus: {},
      orderReservedBy: {},
      putawayQueue: [],
      packQueue: [],
      shipQueue: [],
      counters: emptyCounters(),
      shippedByDock: {},
      docks: null,
      boxAllocations: {},
      events: [],
      queueVersion: 0,

      setDocks(docks) {
        if (JSON.stringify(get().docks) !== JSON.stringify(docks)) set({ docks });
      },

      addAsn(asn, received) {
        set((s) => ({ asns: [...s.asns, asn], asnReceived: { ...s.asnReceived, [asn.asnNumber]: received }, queueVersion: s.queueVersion + 1 }));
      },

      addOrders(orders) {
        set((s) => ({
          orders: [...s.orders, ...orders],
          orderStatus: { ...s.orderStatus, ...Object.fromEntries(orders.map((o) => [o.orderNumber, 'PENDING'])) },
          queueVersion: s.queueVersion + 1,
        }));
      },

      allocateBox(orderNumber, location, quantity) {
        set((s) => ({ boxAllocations: { ...s.boxAllocations, [orderNumber]: { location, quantity } } }));
      },

      load(seed, options) {
        const t = now();
        const connected = options?.connected === true;
        const dataset = connected ? { ...seed, asns: [], orders: [] } : seed;
        // Cartons outlive a visit in connected mode: never reuse the numbers of an earlier one.
        if (connected) seq = Math.floor(t);
        // Shift start with work in progress: the first orders were already picked (totes at PACK-IN) or
        // packed (parcels on the chutes), so the packing and shipping crews are busy from the first minute.
        const picked = dataset.orders.slice(0, 2);
        const packed = dataset.orders.slice(2, 4);
        const wipStatus: Record<string, string> = {
          ...Object.fromEntries(picked.map((o) => [o.orderNumber, 'PICKED'])),
          ...Object.fromEntries(packed.map((o) => [o.orderNumber, 'PACKED'])),
        };
        set({
          ready: true,
          products: Object.fromEntries(dataset.products.map((p) => [p.sku, p])),
          inventory: Object.fromEntries(dataset.inventory.map((r) => [r.locationCode, { ...r }])),
          inventoryVersion: 1,
          asns: dataset.asns.map((a) => ({ ...a, status: 'ARRIVED' })),
          asnReceived: {},
          inboundReservations: [],
          orders: dataset.orders,
          orderCursor: picked.length + packed.length,
          orderStatus: { ...Object.fromEntries(dataset.orders.map((o) => [o.orderNumber, o.status])), ...wipStatus },
          orderReservedBy: {},
          // A few cartons already inspected and waiting for putaway so the putaway crew starts busy.
          putawayQueue: dataset.asns.slice(0, 2).flatMap((a) =>
            a.items.slice(0, 2).map((it) => ({
              id: nextId('CTN'),
              asnNumber: a.asnNumber,
              sku: it.sku,
              quantity: CARTON_UNITS,
              availableAt: t,
              reservedBy: null,
              takenAt: null,
            })),
          ),
          packQueue: picked.map((o) => ({ orderNumber: o.orderNumber, availableAt: t, reservedBy: null, taken: false })),
          shipQueue: packed.map((o, i) => ({ orderNumber: o.orderNumber, dock: OUT_DOCKS[i % OUT_DOCKS.length], availableAt: t, reservedBy: null, taken: false })),
          counters: emptyCounters(),
          shippedByDock: {},
          docks: connected ? {} : null,
          boxAllocations: {},
          events: [],
          queueVersion: 1,
        });
      },

      reserveInboundCarton(npc, dock) {
        const state = get();
        let asns = state.asns;
        const remaining = (asn: Asn, sku: string, expected: number) => {
          const received = state.asnReceived[asn.asnNumber]?.[sku] ?? 0;
          const reserved = state.inboundReservations
            .filter((r) => r.asnNumber === asn.asnNumber && r.sku === sku)
            .reduce((sum, r) => sum + r.quantity, 0);
          return expected - received - reserved;
        };
        let found: { asn: Asn; sku: string; left: number } | null = null;
        for (const asn of asns) {
          if (dock && asn.dock !== dock) continue;
          if (state.docks && state.docks[asn.dock] !== asn.asnNumber) continue; // no truck, nothing to unload
          for (const item of asn.items) {
            const left = remaining(asn, item.sku, item.expectedQuantity);
            if (left > 0) {
              found = { asn, sku: item.sku, left };
              break;
            }
          }
          if (found) break;
        }
        if (!found && state.docks) return null;
        if (!found) {
          const asn = generateAsn(state, dock);
          asns = [...asns, asn];
          found = { asn, sku: asn.items[0].sku, left: asn.items[0].expectedQuantity };
        }
        const reservation: InboundReservation = {
          cartonId: nextId('CTN'),
          asnNumber: found.asn.asnNumber,
          dock: found.asn.dock,
          sku: found.sku,
          quantity: Math.min(CARTON_UNITS, found.left),
          reservedBy: npc,
        };
        set({ asns, inboundReservations: [...state.inboundReservations, reservation] });
        return reservation;
      },

      releaseInbound(cartonId) {
        set((s) => ({ inboundReservations: s.inboundReservations.filter((r) => r.cartonId !== cartonId) }));
      },

      reservePutawayCarton(npc) {
        const t = now();
        const carton = get().putawayQueue.find((c) => !c.reservedBy && c.availableAt <= t);
        if (!carton) return null;
        set((s) => ({ putawayQueue: s.putawayQueue.map((c) => (c.id === carton.id ? { ...c, reservedBy: npc } : c)) }));
        return { ...carton, reservedBy: npc };
      },

      releasePutaway(cartonId) {
        set((s) => ({
          putawayQueue: s.putawayQueue.map((c) => (c.id === cartonId && c.takenAt === null ? { ...c, reservedBy: null } : c)),
        }));
      },

      returnPutawayCarton(cartonId) {
        set((s) => ({
          putawayQueue: s.putawayQueue.map((c) => (c.id === cartonId ? { ...c, reservedBy: null, takenAt: null } : c)),
          queueVersion: s.queueVersion + 1,
        }));
      },

      reserveOrder(npc) {
        const state = get();
        let { orders, orderCursor } = state;
        if (orderCursor >= orders.length && state.docks) return null;
        if (orderCursor >= orders.length) orders = [...orders, generateOrder(state)];
        const order = orders[orderCursor];
        set((s) => ({
          orders,
          orderCursor: orderCursor + 1,
          orderStatus: { ...s.orderStatus, [order.orderNumber]: 'ALLOCATED' },
          orderReservedBy: { ...s.orderReservedBy, [order.orderNumber]: npc },
        }));
        return order;
      },

      releaseOrder(orderNumber) {
        const status = get().orderStatus[orderNumber];
        set((s) => ({ boxAllocations: without(s.boxAllocations, orderNumber) }));
        if (status === 'PICKING' && get().orders.some((o) => o.orderNumber === orderNumber && o.transfer)) {
          // A whole box that already left the rack: it goes on to PACK-IN, the truck is waiting for it.
          get().apply({ type: 'PICKING_COMPLETED', orderNumber }, 'WMS');
          return;
        }
        if (status === 'PICKING') {
          // Partially picked then aborted: needs a supervisor, never re-pick automatically (double deduction).
          set((s) => ({ orderStatus: { ...s.orderStatus, [orderNumber]: 'PICK_EXCEPTION' } }));
        } else if (status === 'ALLOCATED') {
          // Nothing picked yet: put the order back at the front of the queue.
          set((s) => {
            const orders = s.orders.filter((o) => o.orderNumber !== orderNumber);
            const order = s.orders.find((o) => o.orderNumber === orderNumber);
            if (!order) return {};
            orders.splice(s.orderCursor - 1, 0, order);
            return {
              orders,
              orderCursor: s.orderCursor - 1,
              orderStatus: { ...s.orderStatus, [orderNumber]: 'PENDING' },
            };
          });
        }
      },

      backorder(orderNumber) {
        set((s) => ({ orderStatus: { ...s.orderStatus, [orderNumber]: 'BACKORDER' } }));
      },

      reservePackTote(npc) {
        const t = now();
        const entry = get().packQueue.find((e) => !e.reservedBy && e.availableAt <= t);
        if (!entry) return null;
        set((s) => ({ packQueue: s.packQueue.map((e) => (e.orderNumber === entry.orderNumber ? { ...e, reservedBy: npc } : e)) }));
        return { ...entry, reservedBy: npc };
      },

      releasePackTote(orderNumber) {
        set((s) => ({ packQueue: s.packQueue.map((e) => (e.orderNumber === orderNumber && !e.taken ? { ...e, reservedBy: null } : e)) }));
      },

      returnPackTote(orderNumber) {
        set((s) => ({
          packQueue: s.packQueue.map((e) => (e.orderNumber === orderNumber ? { ...e, reservedBy: null, taken: false } : e)),
          orderStatus: s.orderStatus[orderNumber] === 'PACKING' ? { ...s.orderStatus, [orderNumber]: 'PICKED' } : s.orderStatus,
          queueVersion: s.queueVersion + 1,
        }));
      },

      reserveParcel(npc, dock) {
        const t = now();
        const entry = get().shipQueue.find((e) => !e.reservedBy && e.availableAt <= t && (!dock || e.dock === dock) && (!get().docks || get().docks?.[e.dock ?? '']));
        if (!entry) return null;
        set((s) => ({ shipQueue: s.shipQueue.map((e) => (e.orderNumber === entry.orderNumber ? { ...e, reservedBy: npc } : e)) }));
        return { ...entry, reservedBy: npc };
      },

      releaseParcel(orderNumber) {
        set((s) => ({ shipQueue: s.shipQueue.map((e) => (e.orderNumber === orderNumber && !e.taken ? { ...e, reservedBy: null } : e)) }));
      },

      returnParcel(orderNumber) {
        set((s) => ({
          shipQueue: s.shipQueue.map((e) => (e.orderNumber === orderNumber ? { ...e, reservedBy: null, taken: false } : e)),
          queueVersion: s.queueVersion + 1,
        }));
      },

      recordEvent(event) {
        set((s) => ({ events: pushEvents(s, [event]) }));
      },

      apply(command, actor) {
        const t = now();
        const state = get();
        const events: DomainEvent[] = [];
        switch (command.type) {
          case 'INBOUND_RECEIVED': {
            const transit = routeLength(INBOUND_ROUTE) / CONVEYOR_SPEED;
            const received = state.asnReceived[command.asnNumber] ?? {};
            set({
              asnReceived: { ...state.asnReceived, [command.asnNumber]: { ...received, [command.sku]: (received[command.sku] ?? 0) + command.quantity } },
              inboundReservations: state.inboundReservations.filter((r) => r.cartonId !== command.cartonId),
              putawayQueue: [
                ...state.putawayQueue,
                { id: command.cartonId, asnNumber: command.asnNumber, sku: command.sku, quantity: command.quantity, availableAt: t + transit, reservedBy: null, takenAt: null },
              ],
              counters: { ...state.counters, receivedUnits: state.counters.receivedUnits + command.quantity, receivedCartons: state.counters.receivedCartons + 1 },
            });
            conveyorBus.emit({ id: command.cartonId, kind: 'carton', route: INBOUND_ROUTE, length: routeLength(INBOUND_ROUTE), startedAt: t });
            events.push(makeEvent('inbound.received', command.asnNumber, { sku: command.sku, quantity: command.quantity, cartonId: command.cartonId, actor }));
            break;
          }
          case 'PUTAWAY_PICKED_UP': {
            set({ putawayQueue: state.putawayQueue.map((c) => (c.id === command.cartonId ? { ...c, takenAt: t } : c)) });
            break;
          }
          case 'PUTAWAY_COMPLETED': {
            // Locations hold a single SKU; the putaway planner only targets empty or same-SKU locations.
            const current = state.inventory[command.locationCode];
            const record: InventoryRecord =
              current && current.sku === command.sku
                ? { ...current, quantity: current.quantity + command.quantity }
                : { locationCode: command.locationCode, sku: command.sku, quantity: command.quantity };
            set({
              inventory: { ...state.inventory, [command.locationCode]: record },
              inventoryVersion: state.inventoryVersion + 1,
              putawayQueue: state.putawayQueue.filter((c) => c.id !== command.cartonId),
              counters: { ...state.counters, putawayCartons: state.counters.putawayCartons + 1, putawayUnits: state.counters.putawayUnits + command.quantity },
            });
            events.push(makeEvent('putaway.completed', command.cartonId, { locationCode: command.locationCode, sku: command.sku, quantity: command.quantity, actor }));
            events.push(makeEvent('inventory.updated', command.locationCode, { sku: command.sku, delta: command.quantity, quantity: record.quantity }));
            break;
          }
          case 'PICK_CONFIRMED': {
            const current = state.inventory[command.locationCode];
            if (!current) break;
            // Never pick more than the location holds (the WMS would reject it as a short pick).
            const picked = Math.min(current.quantity, command.quantity);
            const quantity = current.quantity - picked;
            set({
              inventory: { ...state.inventory, [command.locationCode]: { ...current, quantity } },
              inventoryVersion: state.inventoryVersion + 1,
              boxAllocations: without(state.boxAllocations, command.orderNumber),
              orderStatus: { ...state.orderStatus, [command.orderNumber]: 'PICKING' },
              counters: { ...state.counters, pickedUnits: state.counters.pickedUnits + picked },
            });
            events.push(makeEvent('inventory.updated', command.locationCode, { sku: command.sku, delta: -picked, quantity, orderNumber: command.orderNumber }));
            break;
          }
          case 'PICKING_COMPLETED': {
            set({
              orderStatus: { ...state.orderStatus, [command.orderNumber]: 'PICKED' },
              packQueue: [...state.packQueue, { orderNumber: command.orderNumber, availableAt: t, reservedBy: null, taken: false }],
              counters: { ...state.counters, pickedOrders: state.counters.pickedOrders + 1 },
            });
            events.push(makeEvent('picking.completed', command.orderNumber, { actor }));
            break;
          }
          case 'PACK_TOTE_TAKEN': {
            set({
              packQueue: state.packQueue.map((e) => (e.orderNumber === command.orderNumber ? { ...e, taken: true } : e)),
              orderStatus: { ...state.orderStatus, [command.orderNumber]: 'PACKING' },
            });
            break;
          }
          case 'PACKING_COMPLETED': {
            const dock = state.orders.find((o) => o.orderNumber === command.orderNumber)?.transfer?.dock ?? OUT_DOCKS[state.counters.packedOrders % OUT_DOCKS.length];
            const route = outboundRoute(dock);
            set({
              packQueue: state.packQueue.filter((e) => e.orderNumber !== command.orderNumber),
              shipQueue: [...state.shipQueue, { orderNumber: command.orderNumber, dock, availableAt: t + routeLength(route) / CONVEYOR_SPEED, reservedBy: null, taken: false }],
              orderStatus: { ...state.orderStatus, [command.orderNumber]: 'PACKED' },
              counters: { ...state.counters, packedOrders: state.counters.packedOrders + 1 },
            });
            conveyorBus.emit({ id: command.orderNumber, kind: 'parcel', route, length: routeLength(route), startedAt: t });
            events.push(makeEvent('packing.completed', command.orderNumber, { station: command.station, dock, actor }));
            break;
          }
          case 'SHIP_PARCEL_TAKEN': {
            set({ shipQueue: state.shipQueue.map((e) => (e.orderNumber === command.orderNumber ? { ...e, taken: true } : e)) });
            break;
          }
          case 'SHIPPING_COMPLETED': {
            set({
              shipQueue: state.shipQueue.filter((e) => e.orderNumber !== command.orderNumber),
              orderStatus: { ...state.orderStatus, [command.orderNumber]: 'SHIPPED' },
              counters: { ...state.counters, shippedOrders: state.counters.shippedOrders + 1 },
              shippedByDock: { ...state.shippedByDock, [command.dock]: (state.shippedByDock[command.dock] ?? 0) + 1 },
            });
            events.push(makeEvent('shipping.completed', command.orderNumber, { dock: command.dock, actor }));
            break;
          }
        }
        set((s) => ({ events: events.length ? pushEvents(s, events) : s.events, queueVersion: s.queueVersion + 1 }));
      },
    };
  });
}

export type LocalWms = ReturnType<typeof createLocalWms>;

/** App-wide instance used by the game. Tests create their own with createLocalWms(). */
export const localWms = createLocalWms();
