/**
 * Rules and scoring of the mini-games, free of rendering (the overlay components draw them; tests
 * check them). Coordinates are pixels of each game's play area.
 */
import { between, clamp01, rng, shuffle, speedScore } from './rng';
import type { ProductCard } from './types';

export interface Vec {
  x: number;
  y: number;
}

// ------------------------------------------------------------------ scan (aim the scanner)

export const SCAN = {
  width: 520,
  height: 270,
  /** Half length of the scanner's laser line (barcode). */
  laserHalf: 105,
  barcodeW: 150,
  barcodeH: 54,
  /** Half size of the scanner's square frame (QR). */
  frameHalf: 50,
  qrSize: 64,
  /** Seconds the trigger must be held on target. */
  hold: 0.35,
  /** Seconds per label before it is keyed in by hand (0 points). */
  limit: 12,
};

/** The label sways a little (the carton / parcel is held by hand): its center at time t. */
export function labelPath(seed: number): (t: number) => Vec {
  const r = rng(seed);
  const base = { x: between(r, 150, SCAN.width - 150), y: between(r, 95, SCAN.height - 95) };
  const amp = { x: between(r, 18, 32), y: between(r, 10, 20) };
  const w = { x: between(r, 0.5, 0.9), y: between(r, 0.6, 1.1) };
  const p = { x: r() * 6.28, y: r() * 6.28 };
  return (t) => ({ x: base.x + amp.x * Math.sin(w.x * t + p.x), y: base.y + amp.y * Math.sin(w.y * t + p.y) });
}

/** Hand tremor added to the aim point. */
export function tremor(seed: number): (t: number) => Vec {
  const r = rng(seed ^ 0x5bd1e995);
  const p = [r() * 6.28, r() * 6.28, r() * 6.28, r() * 6.28];
  return (t) => ({ x: 7 * Math.sin(2.1 * t + p[0]) + 4 * Math.sin(5.3 * t + p[1]), y: 6 * Math.sin(1.7 * t + p[2]) + 4 * Math.sin(4.6 * t + p[3]) });
}

/** The laser line crosses every bar of the barcode. */
export function barcodeAligned(laser: Vec, label: Vec): boolean {
  return Math.abs(laser.y - label.y) <= SCAN.barcodeH / 2 - 6 && Math.abs(laser.x - label.x) <= SCAN.laserHalf - SCAN.barcodeW / 2;
}

/** The whole QR code is inside the scanner frame. */
export function qrAligned(frame: Vec, label: Vec): boolean {
  const tol = SCAN.frameHalf - SCAN.qrSize / 2;
  return Math.abs(frame.x - label.x) <= tol && Math.abs(frame.y - label.y) <= tol;
}

/** `times`: seconds per label (null = keyed in by hand). `missShots`: trigger pulls that read nothing. */
export function scanAccuracy(times: (number | null)[], missShots: number): number {
  if (times.length === 0) return 0;
  const each = times.map((t) => (t === null ? 0 : speedScore(t, 1.4, 5)));
  return clamp01(each.reduce((s, v) => s + v, 0) / each.length - 0.08 * missShots);
}

// ------------------------------------------------------------------ count (receiving inspection)

export const COUNT = { width: 500, height: 250, token: 46, limit: 25 };

export interface CountToken {
  id: number;
  x: number;
  y: number;
  /** Units this token stands for (large cartons are counted in inner packs). */
  units: number;
  /** A unit of another SKU mixed into the carton. */
  odd: boolean;
  rot: number;
}

export const unitsPerToken = (quantity: number) => (quantity <= 24 ? 1 : quantity <= 48 ? 2 : quantity <= 120 ? 5 : 10);

export function countTokens(quantity: number, withOdd: boolean, seed: number): CountToken[] {
  const r = rng(seed);
  const per = unitsPerToken(quantity);
  const n = Math.max(1, Math.ceil(quantity / per));
  const cells = n + (withOdd ? 1 : 0);
  const cols = Math.max(1, Math.ceil(Math.sqrt((cells * COUNT.width) / COUNT.height)));
  const rows = Math.ceil(cells / cols);
  const cw = COUNT.width / cols;
  const ch = COUNT.height / rows;
  const slots = shuffle(Array.from({ length: cols * rows }, (_, i) => i), r).slice(0, cells);
  return slots.map((cell, i) => {
    const odd = withOdd && i === cells - 1;
    const units = odd ? 1 : i === n - 1 ? quantity - per * (n - 1) : per;
    return {
      id: i,
      x: ((cell % cols) + 0.5 + between(r, -0.18, 0.18)) * cw,
      y: (Math.floor(cell / cols) + 0.5 + between(r, -0.18, 0.18)) * ch,
      units,
      odd,
      rot: between(r, -18, 18),
    };
  });
}

export function countAccuracy(o: { seconds: number; tokens: number; doubles: number; wrongClicks: number; oddMissed: boolean }): number {
  const par = 1.5 + 0.3 * o.tokens;
  return clamp01(speedScore(o.seconds, par, par * 1.5) - 0.12 * o.doubles - 0.2 * o.wrongClicks - (o.oddMissed ? 0.35 : 0));
}

// ------------------------------------------------------------------ conveyor (drop into a gap)

export const BELT = { width: 520, speed: 125, boxW: 66, dropX: 260, fall: 0.3, limit: 12, tries: 3 };

export interface BeltCarton {
  /** Left edge at t = 0 (px); the belt moves right. */
  x: number;
  w: number;
}

/** Cartons already on the belt: tight gaps with a usable one every two or three cartons. */
export function beltCartons(seed: number): BeltCarton[] {
  const r = rng(seed);
  const out: BeltCarton[] = [];
  // Lay out from the right edge leftwards, far enough to keep cartons coming for the whole limit.
  let right = BELT.width + 30 - between(r, 0, 60);
  const end = -(BELT.speed * (BELT.limit + 2) + 200);
  let sinceGood = 0;
  while (right > end) {
    const w = between(r, 52, 84);
    out.push({ x: right - w, w });
    const good = sinceGood >= 2 || (sinceGood >= 1 && r() < 0.5);
    const gap = good ? between(r, BELT.boxW + 40, BELT.boxW + 110) : between(r, 14, BELT.boxW - 8);
    sinceGood = good ? 0 : sinceGood + 1;
    right = right - w - gap;
  }
  return out;
}

/** Where the dropped box lands when Space is pressed at `t`: free (with its clearances) or on a carton. */
export function beltLanding(cartons: BeltCarton[], t: number): { ok: boolean; left: number; right: number } {
  const shift = BELT.speed * (t + BELT.fall);
  const a = BELT.dropX - BELT.boxW / 2;
  const b = BELT.dropX + BELT.boxW / 2;
  let left = Infinity;
  let right = Infinity;
  for (const c of cartons) {
    const l = c.x + shift;
    const rgt = l + c.w;
    if (rgt > a && l < b) return { ok: false, left: 0, right: 0 };
    if (rgt <= a) left = Math.min(left, a - rgt);
    if (l >= b) right = Math.min(right, l - b);
  }
  return { ok: true, left: Math.min(left, 200), right: Math.min(right, 200) };
}

export function conveyorAccuracy(o: { left: number; right: number; bumps: number; seconds: number }): number {
  const centering = 1 - Math.abs(o.left - o.right) / (o.left + o.right + 1e-6);
  const room = clamp01(Math.min(o.left, o.right) / 24);
  return clamp01(0.55 * centering + 0.45 * room - 0.3 * o.bumps - Math.max(0, o.seconds - 6) * 0.03);
}

// ------------------------------------------------------------------ slot (push the carton into a rack bay)

export const SLOT = { bayW: 220, boxW: 150, amp: 125, limit: 12, tries: 3 };

/** The carton sways in front of the bay (higher and heavier = faster): offset from the bay center. */
export function slotMotion(level: number, weightKg: number, seed: number): (t: number) => number {
  const r = rng(seed);
  const w = 1.9 + 0.7 * Math.max(0, level - 1) + 0.06 * Math.min(weightKg, 15);
  const p1 = r() * 6.28;
  const p2 = r() * 6.28;
  return (t) => SLOT.amp * (0.8 * Math.sin(w * t + p1) + 0.2 * Math.sin(2.7 * w * t + p2));
}

export function slotCheck(offset: number): { ok: boolean; precision: number } {
  const tol = (SLOT.bayW - SLOT.boxW) / 2;
  return { ok: Math.abs(offset) <= tol, precision: clamp01(1 - Math.abs(offset) / tol) };
}

export function slotAccuracy(o: { precision: number; bumps: number; seconds: number }): number {
  return clamp01(0.25 + 0.75 * o.precision - 0.3 * o.bumps - Math.max(0, o.seconds - 6) * 0.03);
}

// ------------------------------------------------------------------ pick (the right SKU from the shelf)

/** Shelf cards for one pick line: the wanted product among look-alikes (same category first). */
export function pickShelf(target: ProductCard, pool: ProductCard[], seed: number, size = 9): ProductCard[] {
  const r = rng(seed);
  const others = shuffle(
    pool.filter((p) => p.sku !== target.sku),
    r,
  ).sort((a, b) => Number(a.category !== target.category) - Number(b.category !== target.category));
  return shuffle([target, ...others.slice(0, size - 1)], r);
}

export function pickAccuracy(o: { seconds: number; lines: number; units: number; mispicks: number }): number {
  // Reading the pick list and finding the SKU among look-alikes, then one click per unit.
  const par = 1.5 + 0.8 * o.lines + 0.4 * o.units;
  return clamp01(speedScore(o.seconds, par, par * 1.5) - 0.25 * o.mispicks);
}

// ------------------------------------------------------------------ box (smallest box that fits)

export const BOXES = [
  { id: 'XS', name: '극소', capacityL: 1 },
  { id: 'S', name: '소', capacityL: 2.5 },
  { id: 'M', name: '중', capacityL: 5 },
  { id: 'L', name: '대', capacityL: 8 },
  { id: 'XL', name: '특대', capacityL: 14 },
] as const;

/** Void fill (cushioning) needed on top of the products' own volume. */
export const VOID_FILL = 1.25;

export const packVolume = (items: { quantity: number; volumeL: number }[]) => items.reduce((s, i) => s + i.quantity * i.volumeL, 0) * VOID_FILL;

/** Index of the smallest box that holds the items (the largest one if none does). */
export function bestBox(items: { quantity: number; volumeL: number }[]): number {
  const v = packVolume(items);
  const i = BOXES.findIndex((b) => b.capacityL >= v);
  return i < 0 ? BOXES.length - 1 : i;
}

/** A box that is too small cannot be closed; a bigger box than needed wastes material. */
export function judgeBox(index: number, items: { quantity: number; volumeL: number }[]): { fits: boolean; extra: number } {
  const best = bestBox(items);
  return { fits: index >= best, extra: Math.max(0, index - best) };
}

export function boxAccuracy(o: { extra: number; tooSmall: number; seconds: number }): number {
  return clamp01((1 - 0.35 * o.extra) * (0.7 + 0.3 * speedScore(o.seconds, 4, 10)) - 0.25 * o.tooSmall);
}

// ------------------------------------------------------------------ tape (seal the box along its seam)

export const TAPE = { width: 480, height: 250, x1: 70, x2: 410, limit: 9 };

export interface Seam {
  a: Vec;
  b: Vec;
}

export function tapeSeam(seed: number): Seam {
  const r = rng(seed);
  const tilt = Math.tan((between(r, -8, 8) * Math.PI) / 180) * ((TAPE.x2 - TAPE.x1) / 2);
  const cy = TAPE.height / 2 + between(r, -12, 12);
  return { a: { x: TAPE.x1, y: cy - tilt }, b: { x: TAPE.x2, y: cy + tilt } };
}

export const seamY = (s: Seam, x: number) => s.a.y + ((s.b.y - s.a.y) * (x - s.a.x)) / (s.b.x - s.a.x);

/** Coverage (0–1) of the seam by the drawn strips, and their mean distance from it (px). */
export function tapeProgress(strips: Vec[][], seam: Seam): { coverage: number; deviation: number } {
  const spans: [number, number][] = [];
  let dev = 0;
  let n = 0;
  for (const strip of strips) {
    if (strip.length < 2) continue;
    const xs = strip.map((p) => Math.min(TAPE.x2, Math.max(TAPE.x1, p.x)));
    spans.push([Math.min(...xs), Math.max(...xs)]);
    for (const p of strip) {
      if (p.x < TAPE.x1 || p.x > TAPE.x2) continue;
      dev += Math.abs(p.y - seamY(seam, p.x));
      n += 1;
    }
  }
  spans.sort((a, b) => a[0] - b[0]);
  let covered = 0;
  let end = -Infinity;
  for (const [a, b] of spans) {
    const from = Math.max(a, end);
    if (b > from) covered += b - from;
    end = Math.max(end, b);
  }
  return { coverage: clamp01(covered / (TAPE.x2 - TAPE.x1)), deviation: n ? dev / n : 99 };
}

export function tapeAccuracy(o: { coverage: number; deviation: number; seconds: number; strips: number }): number {
  const straight = 1 - clamp01((o.deviation - 3) / 24);
  return clamp01(o.coverage * o.coverage * straight * (0.75 + 0.25 * speedScore(o.seconds, 2, 6)) - 0.08 * Math.max(0, o.strips - 1));
}
