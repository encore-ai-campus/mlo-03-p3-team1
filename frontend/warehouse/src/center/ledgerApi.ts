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

export class LedgerError extends Error {
  constructor(
    message: string,
    /** No clear answer arrived: a change may or may not have been applied. */
    readonly uncertain: boolean,
  ) {
    super(message);
  }
}

const TIMEOUT_MS = 15_000;
const MOVEMENTS = 50;

export type Fetch = (url: string, init: RequestInit) => Promise<Response>;
type Body = { success?: boolean; data?: unknown; error?: { message?: string } } | null;

export class LedgerApi {
  constructor(
    private readonly session: LedgerSession,
    private readonly fetcher: Fetch = (url, init) => fetch(url, init),
  ) {}

  /** Products the center holds (quantity > 0), largest stock first. */
  async stock(centerId: string): Promise<LedgerItem[]> {
    const rows = await this.call<{ id: number; name: string; brand: string; quantity: number }[]>(`/admin/warehouses/${centerId}/stock`);
    return rows.map((r) => ({ sku: String(r.id), name: r.name, brand: r.brand, quantity: Number(r.quantity) }));
  }

  async movements(centerId: string): Promise<Movement[]> {
    const rows = await this.call<{ movement_id: number; created_at: string; product_id: number; product_name: string | null; quantity: number; reason: string; order_id: number | null }[]>(
      `/admin/inventory/movements?warehouse_id=${centerId}&limit=${MOVEMENTS}`,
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

  private async change(path: string, body: object): Promise<StockAfter[]> {
    // Another tab may have signed in as somebody else: the change would be booked under that name.
    await this.session.confirm();
    const { changes } = await this.call<{ changes: { warehouse_id: string; product_id: number; stock: number }[] }>(path, body);
    return changes.map((c) => ({ warehouseId: c.warehouse_id, sku: String(c.product_id), stock: c.stock }));
  }

  private async call<T>(path: string, body?: object): Promise<T> {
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
        signal: AbortSignal.timeout(TIMEOUT_MS),
      });
      json = (await response.json().catch(() => null)) as Body;
    } catch {
      throw new LedgerError('재고 서버에 연결하지 못했어요.', true);
    }
    const [route] = path.split('?');
    if (response.ok && json?.success && json.data != null) {
      this.session.accepted(route);
      return json.data as T;
    }
    if (response.status === 401) {
      this.session.refused(route);
      throw new LedgerError('로그인이 만료됐어요. 로그인한 뒤 다시 시도하세요.', false);
    }
    // A 4xx is a clear refusal; anything else leaves the outcome open.
    const refused = response.status >= 400 && response.status < 500;
    throw new LedgerError(json?.error?.message ?? (refused ? '요청이 거절됐어요. 입력값을 확인하세요.' : '재고 서버가 응답하지 못했어요.'), !refused);
  }
}

const toItems = (lines: LedgerLine[]) => lines.map((l) => ({ product_id: Number(l.sku), quantity: l.quantity }));
