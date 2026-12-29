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
});
