/** Client of the stock ledger API (backend/services/inventory). The admin login cookie is sent by the browser. */

/** What the ledger needs of the admin login (AdminSession). */
export interface LedgerSession {
  /** Throws unless the admin of this center is still signed in. */
  confirm(): Promise<void>;
  /** The ledger refused the login for this path. */
  refused(path: string): void;
  /** The ledger accepted the login for this path. */
  accepted(path: string): void;
}

export interface LedgerItem {
  sku: string;
  name: string;
  brand: string;
  quantity: number;
}

export interface CatalogItem {
  sku: string;
  name: string;
  brand: string;
  categoryId: number;
}

export interface Movement {
  id: number;
  at: string;
  sku: string;
  product: string;
  quantity: number;
  reason: string;
  orderId: number | null;
}

export interface LedgerLine {
  sku: string;
  quantity: number;
}

/** Stock of one product at one place after a change. */
export interface StockAfter {
  warehouseId: string;
  sku: string;
  stock: number;
}

/** Steps of an order in the warehouse, in this order (backend/common/shipment/workflow.py). */
export type ShipmentStatus = 'REQUESTED' | 'PICKING' | 'PICKED' | 'PACKING' | 'PACKED' | 'SHIPPED' | 'DELIVERED' | 'CANCELED';
export type ShipmentEvent = 'PICKING_STARTED' | 'PICKING_COMPLETED' | 'PACKING_STARTED' | 'PACKING_COMPLETED' | 'SHIPPING_COMPLETED';

export interface ShipmentItem {
  sku: string;
  name: string;
  quantity: number;
  lotCode: string | null;
  /** YYYY-MM-DD */
  expiresOn: string | null;
}

/** An online order this center has to ship. */
export interface Shipment {
  id: number;
  orderId: number;
  status: ShipmentStatus;
  /** Epoch seconds. */
  statusChangedAt: number;
  items: ShipmentItem[];
}

export interface ShipmentSettings {
  /** New orders become shipments. */
  enabled: boolean;
  /** The automatic worker of the server is alive. */
  workerRunning: boolean;
  /** Minutes a new order waits so the customer can still cancel it. */
  waitMinutes: number;
}

export interface ShipmentApi {
  /** Orders not shipped yet, oldest first. */
  shipments(centerId: string): Promise<Shipment[]>;
  /** Takes one order for two minutes, or extends the one already held. null: nothing to take. */
  claimShipment(centerId: string): Promise<Shipment | null>;
  /** `changed: false`: the step had been recorded before. */
  recordShipment(id: number, event: ShipmentEvent): Promise<{ status: ShipmentStatus; changed: boolean }>;
  shipmentSettings(): Promise<ShipmentSettings>;
}

export class LedgerError extends Error {
  constructor(
    message: string,
    /** No clear answer arrived: a change may or may not have been applied. */
    readonly uncertain: boolean,
    /** Code of a refusal (SHIPMENT_CANCELED, ...). */
    readonly code: string | null = null,
  ) {
    super(message);
  }
}

const TIMEOUT_MS = 15_000;
const MOVEMENTS = 50;
/** Most the server returns at once. */
const SHIPMENTS = 200;

export type Fetch = (url: string, init: RequestInit) => Promise<Response>;
type Body = { success?: boolean; data?: unknown; error?: { code?: string; message?: string } } | null;
type ShipmentRow = {
  shipment_id: number;
  order_id: number;
  status: ShipmentStatus;
  status_changed_at: string;
  items: { product_id: number; product_name: string | null; quantity: number; lot_code: string | null; expires_on: string | null }[];
};

export class LedgerApi implements ShipmentApi {
  constructor(
    private readonly session: LedgerSession,
    private readonly fetcher: Fetch = (url, init) => fetch(url, init),
  ) {}

  /** Products the center holds (quantity > 0), largest stock first. */
  async stock(centerId: string, signal?: AbortSignal): Promise<LedgerItem[]> {
    const rows = await this.call<{ id: number; name: string; brand: string; quantity: number }[]>(`/admin/warehouses/${centerId}/stock`, { signal });
    return rows.map((r) => ({ sku: String(r.id), name: r.name, brand: r.brand, quantity: Number(r.quantity) }));
  }

  async movements(centerId: string, signal?: AbortSignal): Promise<Movement[]> {
    const rows = await this.call<{ movement_id: number; created_at: string; product_id: number; product_name: string | null; quantity: number; reason: string; order_id: number | null }[]>(
      `/admin/inventory/movements?warehouse_id=${centerId}&limit=${MOVEMENTS}`,
      { signal },
    );
    return rows.map((r) => ({
      id: r.movement_id,
      at: r.created_at.slice(0, 16).replace('T', ' '),
      sku: String(r.product_id),
      product: r.product_name ?? String(r.product_id),
      quantity: r.quantity,
      reason: r.reason,
      orderId: r.order_id,
    }));
  }

  /** Every product of the shop (public), also those the center has none of. */
  async catalog(): Promise<CatalogItem[]> {
    const { products } = await this.call<{ products: { id: number; name: string; brand: string; category: number }[] }>('/user/products');
    return products.map((p) => ({ sku: String(p.id), name: p.name, brand: p.brand, categoryId: p.category }));
  }

  receive(centerId: string, lines: LedgerLine[]): Promise<StockAfter[]> {
    return this.change('/admin/inventory/receipts', { warehouse_id: centerId, items: toItems(lines) });
  }

  transfer(from: string, to: string, lines: LedgerLine[]): Promise<StockAfter[]> {
    return this.change('/admin/inventory/transfers', { from_warehouse_id: from, to_warehouse_id: to, items: toItems(lines) });
  }

  async shipments(centerId: string): Promise<Shipment[]> {
    return (await this.call<ShipmentRow[]>(`/admin/shipments?warehouse_id=${centerId}&limit=${SHIPMENTS}`)).map(toShipment);
  }

  async claimShipment(centerId: string): Promise<Shipment | null> {
    await this.session.confirm();
    const row = await this.call<ShipmentRow | null>('/admin/shipments/claim', { body: { warehouse_id: centerId }, nullable: true });
    return row && toShipment(row);
  }

  async recordShipment(id: number, event: ShipmentEvent): Promise<{ status: ShipmentStatus; changed: boolean }> {
    await this.session.confirm();
    const { status, changed } = await this.call<{ status: ShipmentStatus; changed: boolean }>(`/admin/shipments/${id}/events`, { body: { event_type: event } });
    return { status, changed };
  }

  async shipmentSettings(): Promise<ShipmentSettings> {
    const s = await this.call<{ enabled: boolean; worker_running: boolean; minutes: { wait: number } }>('/admin/shipments/settings');
    return { enabled: s.enabled, workerRunning: s.worker_running, waitMinutes: s.minutes.wait };
  }

  private async change(path: string, body: object): Promise<StockAfter[]> {
    // Another tab may have signed in as somebody else: the change would be booked under that name.
    await this.session.confirm();
    const { changes } = await this.call<{ changes: { warehouse_id: string; product_id: number; stock: number }[] }>(path, { body });
    return changes.map((c) => ({ warehouseId: c.warehouse_id, sku: String(c.product_id), stock: c.stock }));
  }

  /** `nullable`: an explicit null is an answer too. `signal`: the answer is not needed any more. */
  private async call<T>(path: string, { body, nullable = false, signal }: { body?: object; nullable?: boolean; signal?: AbortSignal } = {}): Promise<T> {
    const timeout = AbortSignal.timeout(TIMEOUT_MS);
    let response: Response;
    let json: Body;
    try {
      response = await this.fetcher(`/api/v1${path}`, {
        method: body ? 'POST' : 'GET',
        // Other sites cannot add this header: the server refuses changes without it.
        headers: { 'X-Omni-Request': '1', ...(body && { 'Content-Type': 'application/json' }) },
        body: body && JSON.stringify(body),
        cache: 'no-store',
        redirect: 'error',
        // Older browsers cannot combine the two: there the read only runs on, its answer is dropped anyway.
        signal: signal && 'any' in AbortSignal ? AbortSignal.any([signal, timeout]) : timeout,
      });
      json = (await response.json().catch(() => null)) as Body;
    } catch {
      throw new LedgerError('재고 서버에 연결하지 못했어요.', true);
    }
    const [route] = path.split('?');
    if (response.ok && json?.success && (json.data != null || (nullable && json.data === null))) {
      this.session.accepted(route);
      return json.data as T;
    }
    if (response.status === 401) {
      this.session.refused(route);
      throw new LedgerError('로그인이 만료됐어요. 로그인한 뒤 다시 시도하세요.', false);
    }
    // A 4xx is a clear refusal; anything else leaves the outcome open.
    const refused = response.status >= 400 && response.status < 500;
    throw new LedgerError(json?.error?.message ?? (refused ? '요청이 거절됐어요. 입력값을 확인하세요.' : '재고 서버가 응답하지 못했어요.'), !refused, json?.error?.code ?? null);
  }
}

const toItems = (lines: LedgerLine[]) => lines.map((l) => ({ product_id: Number(l.sku), quantity: l.quantity }));

const toShipment = (r: ShipmentRow): Shipment => ({
  id: r.shipment_id,
  orderId: r.order_id,
  status: r.status,
  statusChangedAt: Date.parse(r.status_changed_at) / 1000,
  items: r.items.map((i) => ({ sku: String(i.product_id), name: i.product_name ?? `상품 ${i.product_id}`, quantity: i.quantity, lotCode: i.lot_code, expiresOn: i.expires_on })),
});
