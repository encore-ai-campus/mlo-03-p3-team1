import { describe, expect, it } from 'vitest';
import type { InventoryRecord } from '../domain/types';
import { SLOT_BY_CODE } from '../game/world/racks';
import { PUTAWAY_RESERVE, rackTargets, stockRacks } from './racking';

const units = (inv: Record<string, InventoryRecord>, sku: string) => Object.values(inv).reduce((s, r) => s + (r.sku === sku ? r.quantity : 0), 0);
const boxes = (inv: Record<string, InventoryRecord>, sku: string) => Object.values(inv).reduce((s, r) => s + (r.sku === sku && !r.locationCode.startsWith('P') ? Math.floor(r.quantity / 20) : 0), 0);

describe('stockRacks', () => {
  it('places whole boxes in storage and loose units on the pick shelves', () => {
    const inv = stockRacks({}, new Map([['1', 149], ['2', 7]]), {});
    expect([units(inv, '1'), units(inv, '2')]).toEqual([149, 7]);
    expect(boxes(inv, '1')).toBe(7);
    expect(Object.values(inv).filter((r) => r.sku === '2').every((r) => SLOT_BY_CODE.get(r.locationCode)?.kind === 'PICK')).toBe(true);
  });

  it('holds the largest center (30 products of 543); room for putaway stays on low and high levels, however much is added', () => {
    const inv = stockRacks({}, new Map(Array.from({ length: 30 }, (_, i) => [String(i), 543])), {});
    for (let i = 0; i < 30; i += 1) expect(units(inv, String(i))).toBe(543);
    const full = stockRacks(inv, new Map([['x', 100_000]]), {});
    const free = [...SLOT_BY_CODE.values()].filter((s) => s.kind === 'STORAGE' && !full[s.code]);
    expect(free).toHaveLength(PUTAWAY_RESERVE);
    expect(free.filter((s) => s.level <= 2)).toHaveLength(8);
  });

  it('follows the ledger without breaking boxes, and keeps promised boxes in place', () => {
    const first = stockRacks({}, new Map([['1', 240]]), {});
    const code = Object.keys(first)[1];
    const next = stockRacks(first, new Map([['1', 45]]), { [code]: 20 });
    expect(units(next, '1')).toBe(45);
    expect(boxes(next, '1')).toBe(2);
    expect(next[code].quantity).toBeGreaterThanOrEqual(20);
    expect(stockRacks(next, new Map([['1', 45]]), {})).toBe(next);
    expect(units(stockRacks(next, new Map([['1', 0]]), {}), '1')).toBe(0);
  });
});

describe('rackTargets', () => {
  it('leaves out what was picked for real orders, never below zero', () => {
    const work = { orderStatus: {}, asnReceived: {}, putawayQueue: [] };
    const targets = rackTargets(['1', '2', '3'], () => 10, 'DC-01', [], work, { '1': 4, '2': 11, '9': 1 });
    expect([...targets]).toEqual([['1', 6], ['2', 0], ['3', 10]]);
  });
});
