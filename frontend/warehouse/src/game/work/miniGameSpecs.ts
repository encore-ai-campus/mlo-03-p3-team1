/**
 * Builds the mini-game of a work step from the WMS data of the job (the carton's product and
 * quantity, the order's lines, the parcel's waybill…).
 */
import { CATEGORY_META } from '../../domain/types';
import type { LocalWms } from '../../mock/localWms';
import type { MiniGameSpec, ProductCard, ScanLabel } from '../minigames/types';

const CARTON_TARE_KG = 0.5;
const PARCEL_BOX_KG = 0.3;

export interface OrderLine {
  sku: string;
  quantity: number;
}

export class MiniGameSpecs {
  constructor(
    private readonly wms: LocalWms,
    private readonly random: () => number,
  ) {}

  card(sku: string): ProductCard {
    const p = this.wms.getState().products[sku];
    return { sku, name: p?.name ?? sku, color: p ? CATEGORY_META[p.category].color : '#94a3b8', category: p?.category };
  }

  orderLines(orderNumber: string): OrderLine[] {
    return this.wms.getState().orders.find((o) => o.orderNumber === orderNumber)?.items.map((i) => ({ sku: i.sku, quantity: i.quantity })) ?? [];
  }

  cartonWeight(sku: string, quantity: number): number {
    return quantity * (this.wms.getState().products[sku]?.weightKg ?? 0.3) + CARTON_TARE_KG;
  }

  /** A packed parcel: the order's products plus the box (1 kg when the order is unknown). */
  parcelWeight(orderNumber: string): number {
    const lines = this.orderLines(orderNumber);
    if (lines.length === 0) return 1;
    const products = this.wms.getState().products;
    return lines.reduce((s, l) => s + l.quantity * (products[l.sku]?.weightKg ?? 0.3), 0) + PARCEL_BOX_KG;
  }

  /** Dock: the supplier's carton label (the carton itself is assigned once the scan is done). */
  cartonLabel(dock: string): MiniGameSpec {
    const code = ean13(this.random);
    return { kind: 'scan', variant: 'barcode', title: `${dock} 입고 박스 라벨 스캔`, labels: [{ title: '공급처 박스 라벨', lines: [`도크 ${dock}`, 'ASN 입고 예정분'], code }], seed: this.seed() };
  }

  count(sku: string, quantity: number): MiniGameSpec {
    const product = this.card(sku);
    // Sometimes a unit of another category is mixed in (supplier packing error) and must be separated.
    const others = Object.values(this.wms.getState().products).filter((p) => p.category !== product.category);
    const odd = others.length && this.random() < 0.45 ? this.card(others[Math.floor(this.random() * others.length)].sku) : null;
    return { kind: 'count', title: `수량 검수 · ${product.name} ${quantity}개`, product, quantity, odd, seed: this.seed() };
  }

  conveyor(sku: string): MiniGameSpec {
    return { kind: 'conveyor', title: '입고 컨베이어 투입', product: this.card(sku), seed: this.seed() };
  }

  slot(location: string, level: number, weightKg: number): MiniGameSpec {
    return { kind: 'slot', title: `${location} 적치 (${level}층)`, location, level, weightKg, seed: this.seed() };
  }

  pick(lines: { sku: string; quantity: number; location: string }[]): MiniGameSpec {
    const pool = Object.keys(this.wms.getState().products).map((sku) => this.card(sku));
    return { kind: 'pick', title: `${lines[0]?.location ?? ''} 피킹`, lines: lines.map((l) => ({ ...this.card(l.sku), quantity: l.quantity, location: l.location })), pool, seed: this.seed() };
  }

  /** A whole box of one product from a storage rack: one pick instead of one per unit. */
  pickBox(line: { sku: string; quantity: number; location: string }): MiniGameSpec {
    const pool = Object.keys(this.wms.getState().products).map((sku) => this.card(sku));
    const card = this.card(line.sku);
    return { kind: 'pick', title: `${line.location} 박스 피킹 (${line.quantity}개입)`, lines: [{ ...card, quantity: 1, location: line.location }], pool, seed: this.seed() };
  }

  boxLabel(orderNumber: string, destination: string): MiniGameSpec {
    return { kind: 'scan', variant: 'barcode', title: `${orderNumber} 박스 라벨 확인`, labels: [{ title: '센터 간 이동 박스', lines: [orderNumber, `도착 ${destination}`], code: ean13(this.random) }], seed: this.seed() };
  }

  box(orderNumber: string): MiniGameSpec {
    const products = this.wms.getState().products;
    const lines = this.orderLines(orderNumber);
    const items = (lines.length ? lines : [{ sku: Object.keys(products)[0] ?? 'SKU', quantity: 1 }]).map((l) => ({ ...this.card(l.sku), quantity: l.quantity, volumeL: products[l.sku]?.volumeL ?? 0.5 }));
    return { kind: 'box', title: `${orderNumber} 포장 박스 선택`, orderNumber, items, seed: this.seed() };
  }

  tape(orderNumber: string): MiniGameSpec {
    return { kind: 'tape', title: `${orderNumber} 테이핑 · 송장 부착`, orderNumber, seed: this.seed() };
  }

  /** Loading: the waybill of every parcel carried (QR code). */
  waybills(orders: string[], dock: string): MiniGameSpec {
    const labels: ScanLabel[] = orders.map((orderNumber) => ({ title: '택배 송장', lines: [orderNumber, `출고 도크 ${dock}`], code: trackingNumber(orderNumber) }));
    return { kind: 'scan', variant: 'qr', title: `${dock} 상차 · 송장 스캔${orders.length > 1 ? ` ${orders.length}건` : ''}`, labels, seed: this.seed() };
  }

  private seed(): number {
    return Math.floor(this.random() * 2 ** 31);
  }
}

/** 13 digits with a valid EAN-13 check digit. */
function ean13(random: () => number): string {
  const digits = Array.from({ length: 12 }, (_, i) => (i === 0 ? 8 : Math.floor(random() * 10)));
  const sum = digits.reduce((s, d, i) => s + d * (i % 2 ? 3 : 1), 0);
  return [...digits, (10 - (sum % 10)) % 10].join('');
}

/** Tracking number shown on the waybill (derived from the order: stable for the same parcel). */
export function trackingNumber(orderNumber: string): string {
  const digits = orderNumber.replace(/\D/g, '').slice(-10).padStart(10, '0');
  return `VW${digits}`;
}
