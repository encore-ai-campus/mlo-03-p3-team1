/**
 * Domain types shared by the 3D game, the local (mock) simulation and the backend API client.
 * They mirror the backend data model (docs/DATABASE.md) using camelCase.
 */

export type ZoneId =
  | 'RECEIVING'
  | 'INSPECTION'
  | 'STORAGE'
  | 'PICKING'
  | 'PACKING'
  | 'SHIPPING'
  | 'OFFICE'
  | 'REST'
  | 'LOBBY';

export type NpcJob = 'RECEIVING' | 'FORKLIFT' | 'PUTAWAY' | 'PICKING' | 'PACKING' | 'SHIPPING' | 'MANAGER';

export type ProductCategory = 'SKINCARE' | 'SUNCARE' | 'CLEANSING' | 'MAKEUP' | 'HAIRCARE' | 'BODYCARE';

export interface Product {
  sku: string;
  barcode: string;
  name: string;
  category: ProductCategory;
  weightKg: number;
  volumeL: number;
  storageCondition: string;
}

/** One SKU per location in the current model (see docs/PRD_REVIEW.md for mixed-SKU locations). */
export interface InventoryRecord {
  locationCode: string;
  sku: string;
  quantity: number;
}

export interface AsnItem {
  sku: string;
  expectedQuantity: number;
}

export interface Asn {
  asnNumber: string;
  supplierCode: string;
  dock: string;
  status: string;
  expectedAt: string;
  items: AsnItem[];
}

export interface OrderItem {
  sku: string;
  quantity: number;
  /** Lot the server set aside for a real order. */
  lot?: { code: string; expiresOn: string | null };
}

export interface Order {
  orderNumber: string;
  status: string;
  priority: number;
  items: OrderItem[];
  /** Connected mode: one box of a transfer to another center, loaded on the truck at `dock`. */
  transfer?: { id: string; dock: string; to: string };
  /** Connected mode: an online order of the shop (center/liveOrders.ts), loaded on the parcel truck at `dock`. */
  shipment?: { id: number; dock: string };
}

export interface Supplier {
  code: string;
  name: string;
}

export interface NpcSeed {
  npcCode: string;
  name: string;
  job: NpcJob;
  movementSpeed: number;
  workSpeed: number;
  restTendency: number;
  persona: string;
  /** Milestone in which this NPC is first rendered (1 = Walkable Warehouse). */
  milestone: number;
}

export interface WarehouseDataset {
  products: Product[];
  inventory: InventoryRecord[];
  asns: Asn[];
  orders: Order[];
  suppliers: Supplier[];
  npcs: NpcSeed[];
}

export const CATEGORY_META: Record<ProductCategory, { name: string; color: string }> = {
  SKINCARE: { name: '스킨케어', color: '#7DB9E8' },
  SUNCARE: { name: '선케어', color: '#F7C948' },
  CLEANSING: { name: '클렌징', color: '#8FD3C1' },
  MAKEUP: { name: '메이크업', color: '#F28FAD' },
  HAIRCARE: { name: '헤어케어', color: '#B39DDB' },
  BODYCARE: { name: '바디케어', color: '#F5A66B' },
};

export const JOB_META: Record<NpcJob, { name: string; vest: string }> = {
  RECEIVING: { name: '입고', vest: '#3B82F6' },
  FORKLIFT: { name: '지게차', vest: '#FACC15' },
  PUTAWAY: { name: '적치', vest: '#22C55E' },
  PICKING: { name: '피킹', vest: '#F97316' },
  PACKING: { name: '포장', vest: '#A855F7' },
  SHIPPING: { name: '출고', vest: '#EF4444' },
  MANAGER: { name: '관리자', vest: '#1E3A8A' },
};
