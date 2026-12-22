import type {
  Asn,
  InventoryRecord,
  NpcJob,
  NpcSeed,
  Order,
  Product,
  ProductCategory,
  Supplier,
} from './types';

/**
 * The seed JSON (src/data/seed/*.json) uses snake_case.
 * These mappers turn it into the domain objects the game uses.
 */
type Raw = Record<string, unknown>;

const str = (v: unknown, fallback = ''): string => (typeof v === 'string' ? v : v == null ? fallback : String(v));
const num = (v: unknown, fallback = 0): number => {
  const n = typeof v === 'number' ? v : Number(v);
  return Number.isFinite(n) ? n : fallback;
};

export function toProduct(r: Raw): Product {
  return {
    sku: str(r.sku),
    barcode: str(r.barcode),
    name: str(r.name),
    category: str(r.category) as ProductCategory,
    weightKg: num(r.weight_kg ?? r.weight),
    volumeL: num(r.volume_l ?? r.volume),
    storageCondition: str(r.storage_condition, 'ROOM_TEMP'),
  };
}

export function toInventory(r: Raw): InventoryRecord {
  return { locationCode: str(r.location_code), sku: str(r.sku), quantity: num(r.quantity) };
}

export function toAsn(r: Raw): Asn {
  const items = Array.isArray(r.items) ? (r.items as Raw[]) : [];
  return {
    asnNumber: str(r.asn_number),
    supplierCode: str(r.supplier_code),
    dock: str(r.dock),
    status: str(r.status),
    expectedAt: str(r.expected_at),
    items: items.map((i) => ({ sku: str(i.sku), expectedQuantity: num(i.expected_quantity) })),
  };
}

export function toOrder(r: Raw): Order {
  const items = Array.isArray(r.items) ? (r.items as Raw[]) : [];
  return {
    orderNumber: str(r.order_number),
    status: str(r.status),
    priority: num(r.priority, 3),
    items: items.map((i) => ({ sku: str(i.sku), quantity: num(i.quantity, 1) })),
  };
}

export function toSupplier(r: Raw): Supplier {
  return { code: str(r.code), name: str(r.name) };
}

export function toNpcSeed(r: Raw): NpcSeed {
  return {
    npcCode: str(r.npc_code),
    name: str(r.name),
    job: str(r.job ?? r.job_type) as NpcJob,
    movementSpeed: num(r.movement_speed, 1),
    workSpeed: num(r.work_speed, 1),
    restTendency: num(r.rest_tendency, 0.1),
    persona: str(r.persona, '일반'),
    milestone: num(r.milestone, 1),
  };
}
