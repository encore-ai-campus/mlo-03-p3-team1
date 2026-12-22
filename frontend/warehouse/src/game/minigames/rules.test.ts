import { describe, expect, it } from 'vitest';
import { loadDifficulty, stepBalance, BALANCE, type BalanceState } from './balance';
import { gaussian, rng } from './rng';
import {
  barcodeAligned,
  BELT,
  beltCartons,
  beltLanding,
  bestBox,
  BOXES,
  boxAccuracy,
  conveyorAccuracy,
  countAccuracy,
  countTokens,
  judgeBox,
  labelPath,
  pickAccuracy,
  pickShelf,
  qrAligned,
  scanAccuracy,
  SCAN,
  seamY,
  SLOT,
  slotCheck,
  slotMotion,
  TAPE,
  tapeAccuracy,
  tapeProgress,
  tapeSeam,
} from './rules';
import { gradeOf, makeResult } from './types';

describe('mini-game rules', () => {
  it('grades accuracy and clamps points', () => {
    expect(gradeOf(0.95)).toBe('PERFECT');
    expect(gradeOf(0.75)).toBe('GREAT');
    expect(gradeOf(0.5)).toBe('GOOD');
    expect(gradeOf(0.1)).toBe('MISS');
    expect(makeResult('scan', 1.4, 0, 1).points).toBe(100);
    expect(makeResult('scan', Number.NaN, 0, 1).points).toBe(0);
  });

  it('scan: the laser must cross the whole barcode, the QR must fit the frame', () => {
    const label = { x: 200, y: 120 };
    expect(barcodeAligned(label, label)).toBe(true);
    expect(barcodeAligned({ x: 200 + 25, y: 120 + 10 }, label)).toBe(true);
    expect(barcodeAligned({ x: 200 + 40, y: 120 }, label)).toBe(false); // laser too short on one side
    expect(barcodeAligned({ x: 200, y: 120 + SCAN.barcodeH / 2 }, label)).toBe(false); // above / below the bars
    expect(qrAligned({ x: 210, y: 110 }, label)).toBe(true);
    expect(qrAligned({ x: 225, y: 120 }, label)).toBe(false);
    // The label stays inside the scan area.
    const path = labelPath(7);
    for (let t = 0; t < 30; t += 0.5) {
      const p = path(t);
      expect(p.x).toBeGreaterThan(100);
      expect(p.x).toBeLessThan(SCAN.width - 100);
      expect(p.y).toBeGreaterThan(60);
      expect(p.y).toBeLessThan(SCAN.height - 60);
    }
    expect(scanAccuracy([1.0], 0)).toBe(1);
    expect(scanAccuracy([1.0, null], 0)).toBe(0.5);
    expect(scanAccuracy([4], 0)).toBeLessThan(scanAccuracy([2], 0));
    expect(scanAccuracy([1.0], 2)).toBeLessThan(1);
  });

  it('count: tokens add up to the quantity, with one unit of another SKU when asked', () => {
    for (const quantity of [7, 20, 37, 80, 150]) {
      const tokens = countTokens(quantity, true, quantity);
      expect(tokens.filter((t) => !t.odd).reduce((s, t) => s + t.units, 0)).toBe(quantity);
      expect(tokens.filter((t) => t.odd)).toHaveLength(1);
      expect(tokens.length).toBeLessThanOrEqual(26);
      for (const t of tokens) {
        expect(t.x).toBeGreaterThan(0);
        expect(t.y).toBeGreaterThan(0);
      }
    }
    expect(countTokens(20, false, 1).some((t) => t.odd)).toBe(false);
    const clean = countAccuracy({ seconds: 4, tokens: 20, doubles: 0, wrongClicks: 0, oddMissed: false });
    expect(clean).toBe(1);
    expect(countAccuracy({ seconds: 4, tokens: 20, doubles: 0, wrongClicks: 0, oddMissed: true })).toBeLessThan(clean - 0.3);
  });

  it('conveyor: there are gaps to drop into, and cartons to bump', () => {
    for (const seed of [1, 2, 3, 4, 5]) {
      const cartons = beltCartons(seed);
      let ok = 0;
      let bumps = 0;
      for (let t = 0; t < BELT.limit; t += 0.02) (beltLanding(cartons, t).ok ? ok++ : bumps++);
      expect(ok).toBeGreaterThan(20);
      expect(bumps).toBeGreaterThan(20);
    }
    expect(conveyorAccuracy({ left: 30, right: 30, bumps: 0, seconds: 3 })).toBe(1);
    expect(conveyorAccuracy({ left: 2, right: 60, bumps: 0, seconds: 3 })).toBeLessThan(0.5);
    expect(conveyorAccuracy({ left: 30, right: 30, bumps: 1, seconds: 3 })).toBeCloseTo(0.7);
  });

  it('slot: the carton swings through the bay; higher levels swing faster', () => {
    const low = slotMotion(1, 5, 3);
    const high = slotMotion(5, 5, 3);
    const crossings = (f: (t: number) => number) => {
      let n = 0;
      for (let t = 0.01; t < 10; t += 0.01) if (Math.sign(f(t)) !== Math.sign(f(t - 0.01))) n += 1;
      return n;
    };
    expect(crossings(high)).toBeGreaterThan(crossings(low));
    let max = 0;
    for (let t = 0; t < 10; t += 0.01) max = Math.max(max, Math.abs(low(t)));
    expect(max).toBeGreaterThan((SLOT.bayW - SLOT.boxW) / 2);
    expect(slotCheck(0)).toEqual({ ok: true, precision: 1 });
    expect(slotCheck(34).ok).toBe(true);
    expect(slotCheck(36).ok).toBe(false);
  });

  it('pick: the shelf shows the wanted SKU once among look-alikes', () => {
    const pool = Array.from({ length: 20 }, (_, i) => ({ sku: `S${i}`, name: `상품 ${i}`, color: '#000', category: i % 2 ? 'A' : 'B' }));
    const shelf = pickShelf(pool[3], pool, 11);
    expect(shelf).toHaveLength(9);
    expect(shelf.filter((c) => c.sku === 'S3')).toHaveLength(1);
    expect(new Set(shelf.map((c) => c.sku)).size).toBe(9);
    // Same category first: all 9 are category A (10 of them exist).
    expect(shelf.every((c) => c.category === 'A')).toBe(true);
    expect(pickAccuracy({ seconds: 2.5, lines: 1, units: 2, mispicks: 0 })).toBe(1);
    expect(pickAccuracy({ seconds: 2.5, lines: 1, units: 2, mispicks: 1 })).toBeCloseTo(0.75);
    expect(pickAccuracy({ seconds: 8, lines: 1, units: 2, mispicks: 0 })).toBeLessThan(0.5);
  });

  it('box: the smallest box that holds the items with void fill', () => {
    const items = [{ quantity: 3, volumeL: 0.5 }]; // 1.5 L × 1.25 = 1.875 L
    expect(BOXES[bestBox(items)].id).toBe('S');
    expect(judgeBox(0, items)).toEqual({ fits: false, extra: 0 });
    expect(judgeBox(1, items)).toEqual({ fits: true, extra: 0 });
    expect(judgeBox(3, items)).toEqual({ fits: true, extra: 2 });
    expect(BOXES[bestBox([{ quantity: 4, volumeL: 0.889 }, { quantity: 2, volumeL: 0.8 }])].id).toBe('L'); // 6.4 L
    // Every seeded order fits the largest box.
    expect(BOXES[BOXES.length - 1].capacityL).toBeGreaterThanOrEqual(5.85 * 1.25);
    expect(boxAccuracy({ extra: 0, tooSmall: 0, seconds: 3 })).toBe(1);
    expect(boxAccuracy({ extra: 1, tooSmall: 0, seconds: 3 })).toBeCloseTo(0.65);
  });

  it('tape: a straight stroke along the seam seals the box', () => {
    const seam = tapeSeam(5);
    const stroke = Array.from({ length: 30 }, (_, i) => {
      const x = TAPE.x1 - 5 + ((TAPE.x2 - TAPE.x1 + 10) * i) / 29;
      return { x, y: seamY(seam, x) };
    });
    const perfect = tapeProgress([stroke], seam);
    expect(perfect.coverage).toBeCloseTo(1);
    expect(perfect.deviation).toBeLessThan(0.5);
    expect(tapeAccuracy({ ...perfect, seconds: 1.5, strips: 1 })).toBeCloseTo(1);

    const half = tapeProgress([stroke.slice(0, 15)], seam);
    expect(half.coverage).toBeLessThan(0.6);
    const wobbly = tapeProgress([stroke.map((p, i) => ({ x: p.x, y: p.y + (i % 2 ? 14 : -14) }))], seam);
    expect(tapeAccuracy({ ...wobbly, seconds: 1.5, strips: 1 })).toBeLessThan(0.6);
    // Two overlapping strips cover once, but cost a little.
    const two = tapeProgress([stroke.slice(0, 18), stroke.slice(12)], seam);
    expect(two.coverage).toBeCloseTo(1);
    expect(tapeAccuracy({ ...two, seconds: 1.5, strips: 2 })).toBeLessThan(tapeAccuracy({ ...perfect, seconds: 1.5, strips: 1 }));
  });
});

describe('balance', () => {
  const run = (difficulty: number, seconds: number, speed: number, control: ((s: BalanceState) => number) | null, seed: number) => {
    const s: BalanceState = { tilt: 0, vel: 0 };
    const random = rng(seed);
    const gauss = () => gaussian(random);
    const dt = 1 / 60;
    for (let i = 0; i < seconds * 60; i += 1) {
      const lean = control ? control(s) : 0;
      if (stepBalance(s, { lean, speed, running: speed > 5, turnRate: 0 }, difficulty, dt, gauss)) return i * dt;
    }
    return null;
  };

  it('difficulty grows with weight and with every stacked parcel', () => {
    expect(loadDifficulty(2, 1)).toBe(0);
    expect(loadDifficulty(12, 1)).toBe(1);
    expect(loadDifficulty(4, 3)).toBeGreaterThan(loadDifficulty(4, 2));
    expect(loadDifficulty(4, 2)).toBeGreaterThanOrEqual(BALANCE.minDifficulty);
  });

  it('walking with a heavy load and no hands on it, the load falls', () => {
    const falls = [1, 2, 3, 4, 5, 6].map((seed) => run(1, 60, 3.4, null, seed));
    expect(falls.filter((t) => t !== null).length).toBeGreaterThanOrEqual(5);
  });

  it('standing still, the load settles; pushing too long tips it over', () => {
    for (const seed of [1, 2, 3]) expect(run(1.6, 120, 0, null, seed)).toBeNull();
    const s: BalanceState = { tilt: 0, vel: 0 };
    const quiet = () => 0;
    const step = (lean: number, seconds: number) => {
      let fell = false;
      for (let i = 0; i < seconds * 60; i += 1) fell = stepBalance(s, { lean, speed: 0, running: false, turnRate: 0 }, 1, 1 / 60, quiet) || fell;
      return fell;
    };
    step(1, 0.45);
    expect(s.tilt).toBeGreaterThan(0.1);
    step(0, 2.5);
    expect(Math.abs(s.tilt)).toBeLessThan(0.08);
    expect(step(1, 5)).toBe(true);
  });

  it('a player who keeps the needle in the middle carries it across the warehouse', () => {
    // Tap the key opposite to the lean when it drifts past a small dead zone.
    const steady = (s: BalanceState) => {
      const predicted = s.tilt + 0.35 * s.vel;
      return Math.abs(predicted) < 0.12 ? 0 : -Math.sign(predicted);
    };
    for (const seed of [1, 2, 3, 4]) {
      expect(run(1, 60, 3.4, steady, seed)).toBeNull();
      expect(run(1.6, 30, 3.4, steady, seed)).toBeNull();
    }
  });
});
