/**
 * Mini-games of the player's work steps (scan a label, count a carton, drop onto a belt…).
 *
 * A step that has a mini-game carries a spec built from the WMS data of the job; the overlay plays it
 * and hands back a result. The result only scores the player: the WMS outcome of the step is the same
 * whatever the grade (a missed scan is keyed in by hand, a mispick is put back and picked again).
 */

export type MiniGameKind = 'scan' | 'count' | 'conveyor' | 'slot' | 'pick' | 'box' | 'tape';

export interface ProductCard {
  sku: string;
  name: string;
  color: string;
  category?: string;
}

/** A label to scan: a carton label (1D barcode) or a waybill (QR code). */
export interface ScanLabel {
  title: string;
  lines: string[];
  /** Barcode digits or tracking number. */
  code: string;
}

export type MiniGameSpec =
  | { kind: 'scan'; variant: 'barcode' | 'qr'; title: string; labels: ScanLabel[]; seed: number }
  | { kind: 'count'; title: string; product: ProductCard; quantity: number; odd: ProductCard | null; seed: number }
  | { kind: 'conveyor'; title: string; product: ProductCard; seed: number }
  | { kind: 'slot'; title: string; location: string; level: number; weightKg: number; seed: number }
  | { kind: 'pick'; title: string; lines: (ProductCard & { quantity: number; location: string })[]; pool: ProductCard[]; seed: number }
  | { kind: 'box'; title: string; orderNumber: string; items: (ProductCard & { quantity: number; volumeL: number })[]; seed: number }
  | { kind: 'tape'; title: string; orderNumber: string; seed: number };

export type Grade = 'PERFECT' | 'GREAT' | 'GOOD' | 'MISS';

export interface MiniGameResult {
  kind: MiniGameKind;
  /** 0–1. */
  accuracy: number;
  /** 0–100. */
  points: number;
  grade: Grade;
  mistakes: number;
  seconds: number;
  note: string;
}

export const MINIGAME_META: Record<MiniGameKind, { name: string; how: string }> = {
  scan: { name: '바코드 스캔', how: '마우스로 스캐너를 라벨에 겨누고, 맞으면 클릭(또는 Space)을 누른 채 유지하세요.' },
  count: { name: '수량 검수', how: '상품을 하나씩 클릭해 세세요. 다른 상품(SKU)이 섞여 있으면 우클릭으로 분리하세요.' },
  conveyor: { name: '컨베이어 투입', how: '벨트 위 박스 사이에 빈 공간이 투입구에 올 때 Space(또는 클릭)로 내려놓으세요.' },
  slot: { name: '랙 적치', how: '박스가 랙 칸 가운데에 올 때 Space(또는 클릭)로 밀어 넣으세요. 기둥에 부딪히면 다시 해야 해요.' },
  pick: { name: '상품 피킹', how: '피킹 지시와 같은 SKU를 수량만큼 클릭하세요. 다른 상품을 집으면 오피킹이에요.' },
  box: { name: '박스 선택', how: '주문 상품이 다 들어가는 가장 작은 박스를 고르세요. 완충재 공간(25%)도 필요해요.' },
  tape: { name: '테이핑', how: '테이프 시작점(▶)을 누른 채 이음선을 따라 끝까지 드래그하세요.' },
};

export const GRADE_LABEL: Record<Grade, string> = { PERFECT: 'PERFECT', GREAT: 'GREAT', GOOD: 'GOOD', MISS: 'MISS' };

export function gradeOf(accuracy: number): Grade {
  if (accuracy >= 0.9) return 'PERFECT';
  if (accuracy >= 0.7) return 'GREAT';
  if (accuracy >= 0.4) return 'GOOD';
  return 'MISS';
}

export function makeResult(kind: MiniGameKind, accuracy: number, mistakes: number, seconds: number, note = ''): MiniGameResult {
  const a = Math.max(0, Math.min(1, Number.isFinite(accuracy) ? accuracy : 0));
  return { kind, accuracy: a, points: Math.round(a * 100), grade: gradeOf(a), mistakes, seconds: Math.round(seconds * 10) / 10, note };
}
