import { describe, expect, it } from 'vitest';
import { FakeShipments } from './fakeShipments';
import type { LedgerError } from './ledgerApi';

const ITEMS = [{ sku: '7', name: '크림', quantity: 2, lotCode: null, expiresOn: null }];
const code = (p: Promise<unknown>) => p.then(() => null, (e: unknown) => (e as LedgerError).code);

function server(waitMinutes = 0) {
  const clock = { t: 1_000_000 };
  return { clock, api: new FakeShipments(() => clock.t, waitMinutes) };
}

/** The same decisions as backend/common/shipment/workflow.py. */
describe('fake shipment server', () => {
  it('records each step once and in order', async () => {
    const { api } = server();
    const { id } = api.add(1, ITEMS);
    expect(await code(api.recordShipment(id, 'PICKING_STARTED'))).toBe('SHIPMENT_NOT_CLAIMED');
    expect(await api.claimShipment('DC-01')).toMatchObject({ id, orderId: 1, status: 'REQUESTED' });
    expect(await api.recordShipment(id, 'PICKING_STARTED')).toEqual({ status: 'PICKING', changed: true });
    expect(await api.recordShipment(id, 'PICKING_STARTED')).toEqual({ status: 'PICKING', changed: false });
    expect(await code(api.recordShipment(id, 'PACKING_STARTED'))).toBe('SHIPMENT_STEP_INVALID');
    expect(api.recorded).toEqual(['PICKING_STARTED']);
  });

  it('lets go of a claim after two minutes; a running step is never handed out again', async () => {
    const { api, clock } = server();
    const { id } = api.add(1, ITEMS);
    await api.claimShipment('DC-01');
    await api.recordShipment(id, 'PICKING_STARTED');
    clock.t += 119;
    expect(await api.claimShipment('DC-01')).toMatchObject({ id }); // extended
    clock.t += 121;
    expect(await code(api.recordShipment(id, 'PICKING_COMPLETED'))).toBe('SHIPMENT_NOT_CLAIMED');
    expect(await api.claimShipment('DC-01')).toBeNull();
    const picked = api.add(2, ITEMS, 'PICKED');
    expect(await api.claimShipment('DC-01')).toMatchObject({ id: picked.id });
    api.expire(picked.id);
    expect(await code(api.recordShipment(picked.id, 'PACKING_STARTED'))).toBe('SHIPMENT_NOT_CLAIMED');
  });

  it('keeps the time in which the customer may cancel', async () => {
    const { api, clock } = server(10);
    const { id } = api.add(1, ITEMS);
    expect(await api.claimShipment('DC-01')).toBeNull();
    clock.t += 600;
    expect(await api.claimShipment('DC-01')).toMatchObject({ id });
    api.cancel(id);
    expect(await code(api.recordShipment(id, 'PICKING_STARTED'))).toBe('SHIPMENT_CANCELED');
    expect(await api.shipments('DC-01')).toEqual([]);
  });

  it('can lose a request or only its answer', async () => {
    const { api } = server();
    const { id } = api.add(1, ITEMS);
    await api.claimShipment('DC-01');
    api.before = () => { throw new Error('lost'); };
    await expect(api.recordShipment(id, 'PICKING_STARTED')).rejects.toThrow('lost');
    expect(api.status(id)).toBe('REQUESTED');
    api.before = () => {};
    api.after = () => { throw new Error('lost'); };
    await expect(api.recordShipment(id, 'PICKING_STARTED')).rejects.toThrow('lost');
    expect(api.status(id)).toBe('PICKING');
    expect(api.calls).toEqual(['claim', 'PICKING_STARTED', 'PICKING_STARTED']);
  });
});
