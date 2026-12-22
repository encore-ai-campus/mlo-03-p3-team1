import { describe, expect, it } from 'vitest';
import { LedgerApi, LedgerError } from './ledgerApi';

const KEYS = { readKey: 'read', adminToken: 'admin' };
const reply = (status: number, body: unknown) => new Response(typeof body === 'string' ? body : JSON.stringify(body), { status });

function api(answer: () => Response | Promise<Response>) {
  const calls: { url: string; init: RequestInit }[] = [];
  return { calls, api: new LedgerApi(KEYS, async (url, init) => (calls.push({ url, init }), answer())) };
}
const failure = (p: Promise<unknown>) => p.then(() => null, (e: unknown) => e as LedgerError);

describe('ledger API', () => {
  it('reads stock with the read key and registers with the admin token', async () => {
    const read = api(() => reply(200, { success: true, data: [{ id: 7, name: '크림', brand: 'B', total: 50, quantity: 9 }] }));
    expect(await read.api.stock('DC-01')).toEqual([{ sku: '7', name: '크림', brand: 'B', quantity: 9 }]);
    expect(read.calls[0]).toMatchObject({ url: '/api/v1/admin/warehouses/DC-01/stock', init: { method: 'GET', headers: { Authorization: 'Bearer read' } } });

    const write = api(() => reply(200, { success: true, data: { reason: '이동', changes: [{ warehouse_id: 'DC-01', product_id: 7, quantity: -40, stock: 2 }] } }));
    expect(await write.api.transfer('DC-01', 'DC-02', [{ sku: '7', quantity: 40 }])).toEqual([{ warehouseId: 'DC-01', sku: '7', stock: 2 }]);
    expect(write.calls[0]).toMatchObject({ url: '/api/v1/admin/inventory/transfers', init: { method: 'POST', headers: { 'X-Admin-Token': 'admin' } } });
    expect(JSON.parse(write.calls[0].init.body as string)).toEqual({ from_warehouse_id: 'DC-01', to_warehouse_id: 'DC-02', items: [{ product_id: 7, quantity: 40 }] });
  });

  it('tells a clear refusal from an unknown outcome', async () => {
    const refused = await failure(api(() => reply(409, { success: false, error: { message: '재고가 부족해요.' } })).api.receive('DC-01', []));
    expect(refused).toMatchObject({ message: '재고가 부족해요.', uncertain: false });
    for (const answer of [() => reply(502, '<html>'), () => reply(200, 'not json'), () => Promise.reject(new TypeError('network'))]) {
      expect(await failure(api(answer).api.receive('DC-01', []))).toMatchObject({ uncertain: true });
    }
  });

  it('refuses keys that cannot be sent as a header', () => {
    expect(() => new LedgerApi({ readKey: '한글', adminToken: 'x' })).toThrow(LedgerError);
    expect(() => new LedgerApi({ readKey: '', adminToken: 'x' })).toThrow(LedgerError);
  });
});
