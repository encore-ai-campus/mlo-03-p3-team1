/**
 * Fake API for trying the center mode without a backend or database: `npm run fake-api`, then
 * `OMNI_DEV_API_PORT=8100 npm run dev -- --port 5175`. Listens on this computer only.
 *
 * Orders follow the rules of src/center/fakeShipments.ts; a new one arrives every 15 seconds (5 in all).
 */
import { createServer as createHttpServer } from 'node:http';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';

const PORT = 8100;
const ORDERS = 5;
const ORDER_MS = 15_000;
const now = () => Date.now() / 1000;
const utc = (seconds) => new Date(seconds * 1000).toISOString();

// The app's TypeScript cannot be run by Node itself: Vite loads it.
const vite = await createServer({ root: fileURLToPath(new URL('..', import.meta.url)), server: { middlewareMode: true, ws: false, watch: null }, appType: 'custom', logLevel: 'warn' });
const { FakeShipments } = await vite.environments.ssr.runner.import('/src/center/fakeShipments.ts');

const products = Array.from({ length: 12 }, (_, i) => ({ id: 1001 + i, name: `시험 상품 ${i + 1}`, brand: '시험 브랜드', category: (i % 11) * 100 + 101, quantity: 200 - i * 7 }));
const shipments = new FakeShipments(now, 0);
const product = (id) => products.find((p) => p.id === Number(id));

let count = 0;
function addOrder() {
  if (count >= ORDERS) return;
  const lines = [0, 1].slice(0, 1 + (count % 2)).map((k) => products[(count * 2 + k) % products.length]);
  count += 1;
  shipments.add(9000 + count, lines.map((p, k) => ({ sku: String(p.id), name: p.name, quantity: 2 - k, lotCode: `LOT-${p.id}`, expiresOn: '2027-08-31' })));
  console.log(`order ${9000 + count} arrived`);
}
addOrder();
setInterval(addOrder, ORDER_MS);

const toRow = (s) => ({
  shipment_id: s.id,
  order_id: s.orderId,
  status: s.status,
  status_changed_at: utc(s.statusChangedAt),
  items: s.items.map((i) => ({ product_id: Number(i.sku), product_name: i.name, quantity: i.quantity, lot_code: i.lotCode, expires_on: i.expiresOn })),
});

async function answer(method, path, body) {
  const event = /^\/admin\/shipments\/(\d+)\/events$/.exec(path);
  if (method === 'POST' && event) {
    const result = await shipments.recordShipment(Number(event[1]), body.event_type);
    if (result.changed) {
      console.log(`shipment ${event[1]}: ${body.event_type}`);
      // The real server deducts the stock a moment later, in another process.
      if (result.status === 'SHIPPED') setTimeout(() => deduct(Number(event[1])), 5000);
    }
    return { shipment_id: Number(event[1]), ...result };
  }
  switch (`${method} ${path}`) {
    case 'GET /admin/auth/session':
      return { admin_id: 1, name: '시험 관리자', expires_in: 3600 };
    case 'GET /user/products':
      return { products };
    case 'GET /admin/inventory/movements':
      return [];
    case 'GET /admin/shipments':
      console.log('list');
      return (await shipments.shipments('')).map(toRow);
    case 'GET /admin/shipments/settings': {
      const { enabled, workerRunning, waitMinutes } = await shipments.shipmentSettings();
      return { enabled, worker_running: workerRunning, minutes: { wait: waitMinutes } };
    }
    case 'POST /admin/shipments/claim': {
      const shipment = await shipments.claimShipment('');
      return shipment && toRow(shipment);
    }
    default:
      if (method === 'GET' && /^\/admin\/warehouses\/DC-0\d\/stock$/.test(path)) return products.filter((p) => p.quantity > 0);
      throw Object.assign(new Error('가짜 서버에 없는 API입니다.'), { status: 404 });
  }
}

const deducted = new Map();
function deduct(id) {
  for (const { sku, quantity } of deducted.get(id) ?? []) product(sku).quantity -= quantity;
}

createHttpServer(async (request, response) => {
  const { pathname } = new URL(request.url, 'http://localhost');
  let status = 200;
  let result;
  try {
    let text = '';
    for await (const chunk of request) text += chunk;
    for (const s of await shipments.shipments('')) deducted.set(s.id, s.items);
    result = { success: true, data: await answer(request.method, pathname.replace('/api/v1', ''), text ? JSON.parse(text) : null) };
  } catch (err) {
    status = err.status ?? (err.code ? 409 : 500);
    result = { success: false, error: { code: err.code ?? null, message: err.message } };
  }
  response.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' }).end(JSON.stringify(result));
}).listen(PORT, '127.0.0.1', () => console.log(`fake API on http://127.0.0.1:${PORT}`));
