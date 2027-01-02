import { describe, expect, it, vi } from 'vitest';
import { LedgerApi, LedgerError } from './ledgerApi';

const reply = (status: number, body: unknown) => new Response(typeof body === 'string' ? body : JSON.stringify(body), { status });

function api(answer: () => Response | Promise<Response>, confirm = () => Promise.resolve()) {
  const calls: { url: string; init: RequestInit }[] = [];
  const session = { confirm: vi.fn(confirm), refused: vi.fn(), accepted: vi.fn() };
  return { calls, session, api: new LedgerApi(session, async (url, init) => (calls.push({ url, init }), answer())) };
}
const failure = (p: Promise<unknown>) => p.then(() => null, (e: unknown) => e as LedgerError);

describe('ledger API', () => {
  it('sends the header of our own pages and no keys; asks who is signed in before a change only', async () => {
    const read = api(() => reply(200, { success: true, data: [{ id: 7, name: '크림', brand: 'B', total: 50, quantity: 9 }] }));
    expect(await read.api.stock('DC-01')).toEqual([{ sku: '7', name: '크림', brand: 'B', quantity: 9 }]);
    expect(read.calls[0]).toMatchObject({ url: '/api/v1/admin/warehouses/DC-01/stock', init: { method: 'GET', headers: { 'X-Omni-Request': '1' } } });
    expect(read.session.confirm).not.toHaveBeenCalled();

    const write = api(() => reply(200, { success: true, data: { reason: '이동', changes: [{ warehouse_id: 'DC-01', product_id: 7, quantity: -40, stock: 2 }] } }));
    expect(await write.api.transfer('DC-01', 'DC-02', [{ sku: '7', quantity: 40 }])).toEqual([{ warehouseId: 'DC-01', sku: '7', stock: 2 }]);
    expect(write.calls[0]).toMatchObject({ url: '/api/v1/admin/inventory/transfers', init: { method: 'POST', headers: { 'X-Omni-Request': '1', 'Content-Type': 'application/json' } } });
    expect(write.session.confirm).toHaveBeenCalledOnce();
    for (const { init } of [...read.calls, ...write.calls]) expect(Object.keys(init.headers!).join()).not.toMatch(/token|authorization/i);
    expect(JSON.parse(write.calls[0].init.body as string)).toEqual({ from_warehouse_id: 'DC-01', to_warehouse_id: 'DC-02', items: [{ product_id: 7, quantity: 40 }] });
  });

  it('stops a read that is not needed any more', async () => {
    const reads = new AbortController();
    const { calls, session, api: ledger } = api(() => new Promise<Response>(() => undefined));
    void ledger.stock('DC-01', reads.signal).catch(() => undefined);
    void ledger.movements('DC-01', reads.signal).catch(() => undefined);
    void ledger.stock('DC-01').catch(() => undefined);
    expect(calls.map((c) => c.init.signal?.aborted)).toEqual([false, false, false]);
    reads.abort();
    expect(calls.map((c) => c.init.signal?.aborted)).toEqual([true, true, false]);
    expect(session.refused).not.toHaveBeenCalled();
  });

  it('still reads, with the time limit only, in a browser that cannot combine signals', async () => {
    const any = Object.getOwnPropertyDescriptor(AbortSignal, 'any')!;
    Reflect.deleteProperty(AbortSignal, 'any');
    try {
      const { calls, api: ledger } = api(() => reply(200, { success: true, data: [] }));
      expect(await ledger.stock('DC-01', new AbortController().signal)).toEqual([]);
      expect(calls[0].init.signal).toBeInstanceOf(AbortSignal);
    } finally {
      Object.defineProperty(AbortSignal, 'any', any);
    }
  });

  it('tells a clear refusal from an unknown outcome', async () => {
    const refused = await failure(api(() => reply(409, { success: false, error: { message: '재고가 부족해요.' } })).api.receive('DC-01', []));
    expect(refused).toMatchObject({ message: '재고가 부족해요.', uncertain: false });
    for (const answer of [() => reply(502, '<html>'), () => reply(200, 'not json'), () => Promise.reject(new TypeError('network'))]) {
      expect(await failure(api(answer).api.receive('DC-01', []))).toMatchObject({ uncertain: true });
    }
  });

  it('sends no change when the login could not be confirmed', async () => {
    const other = api(() => reply(200, {}), () => Promise.reject(new LedgerError('다른 관리자', false)));
    expect(await failure(other.api.receive('DC-01', []))).toMatchObject({ message: '다른 관리자', uncertain: false });
    expect(other.calls).toEqual([]);
  });

  it('checks the login again when the ledger refuses it; nothing was registered', async () => {
    const expired = api(() => reply(401, { success: false, error: { message: '관리자 로그인이 필요합니다.' } }));
    expect(await failure(expired.api.receive('DC-01', []))).toMatchObject({ message: expect.stringContaining('로그인'), uncertain: false });
    expect(expired.session.refused).toHaveBeenCalledExactlyOnceWith('/admin/inventory/receipts');
    expect(expired.session.accepted).not.toHaveBeenCalled();
  });

  it('claims nothing without an error when no order waits', async () => {
    const none = api(() => reply(200, { success: true, data: null }));
    expect(await none.api.claimShipment('DC-01')).toBeNull();
    expect(none.session.confirm).toHaveBeenCalledOnce();
    expect(none.session.accepted).toHaveBeenCalledOnce();
    expect(none.calls[0].url).toBe('/api/v1/admin/shipments/claim');
    expect(JSON.parse(none.calls[0].init.body as string)).toEqual({ warehouse_id: 'DC-01' });
    // Everywhere else a missing answer stays an unknown outcome.
    expect(await failure(none.api.recordShipment(5, 'PICKING_STARTED'))).toMatchObject({ uncertain: true });
    expect(await failure(none.api.receive('DC-01', []))).toMatchObject({ uncertain: true });
  });

  it('keeps the server code of a refusal', async () => {
    const gone = api(() => reply(409, { success: false, error: { code: 'SHIPMENT_CANCELED', message: '취소된 출고 작업입니다.' } }));
    expect(await failure(gone.api.recordShipment(5, 'PICKING_STARTED'))).toMatchObject({ code: 'SHIPMENT_CANCELED', uncertain: false });
    expect(gone.calls[0].url).toBe('/api/v1/admin/shipments/5/events');
    expect(JSON.parse(gone.calls[0].init.body as string)).toEqual({ event_type: 'PICKING_STARTED' });
    expect(gone.session.confirm).toHaveBeenCalledOnce();
    expect(await failure(api(() => reply(502, '<html>')).api.recordShipment(5, 'PICKING_STARTED'))).toMatchObject({ code: null, uncertain: true });
  });

  it('reads the open shipments of the center and the settings', async () => {
    const row = {
      shipment_id: 9, order_id: 77, status: 'PICKED', status_changed_at: '2027-01-01T00:00:00Z',
      items: [
        { product_id: 7, product_name: '크림', quantity: 2, lot_id: 3, lot_code: 'L-3', expires_on: '2027-08-31' },
        { product_id: 8, product_name: null, quantity: 1, lot_id: null, lot_code: null, expires_on: null },
      ],
    };
    const list = api(() => reply(200, { success: true, data: [row] }));
    expect(await list.api.shipments('DC-01')).toEqual([{
      id: 9, orderId: 77, status: 'PICKED', statusChangedAt: 1_798_761_600,
      items: [
        { sku: '7', name: '크림', quantity: 2, lotCode: 'L-3', expiresOn: '2027-08-31' },
        { sku: '8', name: '상품 8', quantity: 1, lotCode: null, expiresOn: null },
      ],
    }]);
    expect(list.calls[0]).toMatchObject({ url: '/api/v1/admin/shipments?warehouse_id=DC-01&limit=200', init: { method: 'GET' } });
    expect(list.session.confirm).not.toHaveBeenCalled();

    const settings = api(() => reply(200, { success: true, data: { enabled: true, worker_running: false, minutes: { wait: 10, PICKING: 3 } } }));
    expect(await settings.api.shipmentSettings()).toEqual({ enabled: true, workerRunning: false, waitMinutes: 10 });
  });
});
