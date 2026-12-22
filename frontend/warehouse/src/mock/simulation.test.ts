import { describe, expect, it } from 'vitest';
import { getNavGrid } from '../game/navigation/navigation';
import { NpcManager } from '../game/npc/NpcManager';
import { buildNpcProfiles } from '../game/services';
import { zoneAt } from '../game/world/layout';
import { SLOT_BY_CODE } from '../game/world/racks';
import { LocalTaskSource } from './localTaskSource';
import { createLocalWms } from './localWms';
import { loadSeedDataset } from './seed';

/** Deterministic PRNG so the simulation test is reproducible. */
function mulberry32(seed: number) {
  let a = seed;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function setup(npcCount: number, seed = 7) {
  let clock = 1000;
  const random = mulberry32(seed);
  const wms = createLocalWms(() => clock, random);
  const dataset = loadSeedDataset();
  wms.getState().load(dataset);
  const nav = getNavGrid();
  const tasks = new LocalTaskSource(wms, random);
  const profiles = buildNpcProfiles(dataset.npcs, npcCount, tasks, nav);
  const manager = new NpcManager(profiles, nav, tasks, zoneAt, random);
  const totalUnits = () => Object.values(wms.getState().inventory).reduce((s, r) => s + r.quantity, 0);
  const advance = (seconds: number, onStep?: () => void) => {
    const dt = 0.1;
    for (let t = 0; t < seconds; t += dt) {
      clock += dt;
      manager.update(dt, null);
      onStep?.();
    }
  };
  return { wms, manager, totalUnits, advance, nav };
}

describe('local warehouse simulation (5 NPCs)', () => {
  it('runs the whole flow: receiving → putaway → picking → packing → shipping', () => {
    const sim = setup(5);
    const initial = sim.totalUnits();
    expect(initial).toBe(10000);
    expect(sim.manager.brains.map((b) => b.profile.job)).toEqual(['RECEIVING', 'PUTAWAY', 'PICKING', 'PACKING', 'SHIPPING']);

    sim.advance(900, () => {
      for (const b of sim.manager.brains) if (!sim.nav.isWalkable(b.pos) && b.state !== 'RESTING') throw new Error(`${b.profile.code} left the walkable area at ${b.pos.x},${b.pos.z}`);
    });

    const s = sim.wms.getState();
    expect(s.counters.receivedCartons).toBeGreaterThan(0);
    expect(s.counters.putawayCartons).toBeGreaterThan(0);
    expect(s.counters.pickedOrders).toBeGreaterThan(0);
    expect(s.counters.packedOrders).toBeGreaterThan(0);
    expect(s.counters.shippedOrders).toBeGreaterThan(0);
    // Every NPC finished at least one task.
    for (const b of sim.manager.brains) expect(b.completed, b.profile.code).toBeGreaterThan(0);

    // Inventory stays consistent: no negatives, only known locations, single SKU per location.
    for (const r of Object.values(s.inventory)) {
      expect(r.quantity).toBeGreaterThanOrEqual(0);
      expect(SLOT_BY_CODE.has(r.locationCode), r.locationCode).toBe(true);
    }
    // Units are conserved: stock = initial + put away - picked.
    expect(sim.totalUnits()).toBe(initial + s.counters.putawayUnits - s.counters.pickedUnits);

    // Downstream stages never get ahead of upstream ones.
    // (shift starts with 2 picked totes and 2 packed parcels in progress)
    expect(s.counters.shippedOrders).toBeLessThanOrEqual(s.counters.packedOrders + 2);
    expect(s.counters.packedOrders).toBeLessThanOrEqual(s.counters.pickedOrders + 2);
    expect(s.counters.putawayCartons).toBeLessThanOrEqual(s.counters.receivedCartons + 4); // 4 cartons pre-staged at load
  });

  // With everyone on shift the shared spots are crowded: the last ones wait longer for their first job.
  it.each([
    [30, 400],
    [41, 1200],
  ])('keeps %i NPCs moving: everyone finishes work within %i seconds', (count, seconds) => {
    const sim = setup(count, 11);
    expect(sim.manager.brains).toHaveLength(count);
    sim.advance(seconds);
    // Shared spots (cart pickup, dock pallets, PACK-IN) must not deadlock the crew: everyone gets work done.
    const idle = sim.manager.brains.filter((b) => b.completed === 0).map((b) => b.profile.code);
    expect(idle).toEqual([]);
    const s = sim.wms.getState();
    expect(s.counters.receivedCartons).toBeGreaterThan(10);
    expect(s.counters.shippedOrders).toBeGreaterThan(5);
    for (const b of sim.manager.brains) if (b.state !== 'RESTING') expect(sim.nav.isWalkable(b.pos), b.profile.code).toBe(true);
  });
});
