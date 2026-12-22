import { useFrame } from '@react-three/fiber';
import { useMemo, useRef, useState } from 'react';
import { KitInstances, type KitInstance } from '../game/kit/KitModel';
import { TOTE_RACK } from '../game/kit/custom';
import { CONVEYOR_TOP } from '../game/world/conveyors';
import { PROPS, PUTAWAY_STAGE_PALLETS } from '../game/world/layout';
import { DOCKS } from '../game/world/layoutData';
import { localWms } from '../mock/localWms';
import { PACKS, PALLET_TOP, packCapacity, packUnits } from './goods';

interface Counts {
  putaway: number;
  packIn: number;
  chute: Record<string, number>;
  shipped: Record<string, number>;
}

const OUT_DOCKS = DOCKS.items.filter((d) => d.side === 'east');
const TOTE_LIMIT = TOTE_RACK.decks.length * 3;
const CHUTE_LIMIT = 4;
const SHIP_PACK = PACKS.cartonWhite;

function readCounts(): Counts {
  const s = localWms.getState();
  const now = Date.now() / 1000;
  const chute: Record<string, number> = {};
  for (const e of s.shipQueue) if (e.dock && !e.taken && e.availableAt <= now) chute[e.dock] = (chute[e.dock] ?? 0) + 1;
  return {
    putaway: s.putawayQueue.filter((c) => c.takenAt === null && c.availableAt <= now).length,
    packIn: s.packQueue.filter((e) => !e.taken).length,
    chute,
    shipped: s.shippedByDock,
  };
}

const sameCounts = (a: Counts, b: Counts) => JSON.stringify(a) === JSON.stringify(b);
const propById = (id: string) => PROPS.find((p) => p.id === id)!;

/**
 * Loads that mirror the WMS queues with kit models: cartons waiting for putaway on the staging pallets,
 * totes (kit bins) on the PACK-IN rack, parcels at the chute ends and shipped parcels on the outbound
 * pallets. They change only when the WMS state changes.
 */
export function QueueLoads() {
  const [counts, setCounts] = useState<Counts>(readCounts);
  const acc = useRef(0);
  useFrame((_, dt) => {
    acc.current += dt;
    if (acc.current < 0.5) return;
    acc.current = 0;
    const next = readCounts();
    if (!sameCounts(next, counts)) setCounts(next);
  });

  const { cartons, totes, parcels } = useMemo(() => {
    const cartonItems: KitInstance[] = [];
    let remaining = counts.putaway;
    for (const p of PUTAWAY_STAGE_PALLETS) {
      const n = Math.min(packCapacity(PACKS.carton), remaining);
      remaining -= n;
      cartonItems.push(...packUnits(PACKS.carton, p.x, PALLET_TOP, p.z, n));
    }

    const rack = propById('tote-rack-packin');
    const toteItems: KitInstance[] = [];
    for (let i = 0; i < Math.min(TOTE_LIMIT, counts.packIn); i += 1) {
      const deck = TOTE_RACK.decks[Math.floor(i / 3)];
      const along = (i % 3) - 1;
      toteItems.push({ x: rack.x, y: deck + 0.01, z: rack.z + along * 0.58, ry: Math.PI / 2, s: 0.45 });
    }

    const parcelItems: KitInstance[] = [];
    for (const d of OUT_DOCKS) {
      const chute = propById(`chute-${d.id}`);
      const end = chute.x + chute.w / 2 - 0.3;
      for (let i = 0; i < Math.min(CHUTE_LIMIT, counts.chute[d.id] ?? 0); i += 1) parcelItems.push({ x: end - i * 0.45, y: CONVEYOR_TOP, z: d.z, ry: Math.PI / 2, s: 0.85 });
      const shipped = counts.shipped[d.id] ?? 0;
      const perPallet = packCapacity(SHIP_PACK);
      const cycle = shipped % (perPallet * 2);
      ['a', 'b'].forEach((suffix, k) => {
        const pallet = propById(`outbound-pallet-${d.id}-${suffix}`);
        const n = Math.max(0, Math.min(perPallet, cycle - k * perPallet));
        parcelItems.push(...packUnits(SHIP_PACK, pallet.x, PALLET_TOP, pallet.z, n));
      });
    }
    return { cartons: cartonItems, totes: toteItems, parcels: parcelItems };
  }, [counts]);

  return (
    <group>
      <KitInstances id="carton" items={cartons} capacity={PUTAWAY_STAGE_PALLETS.length * packCapacity(PACKS.carton)} />
      <KitInstances id="binGreen" items={totes} capacity={TOTE_LIMIT} />
      <KitInstances id="cartonWhite" items={parcels} capacity={OUT_DOCKS.length * (CHUTE_LIMIT + 2 * packCapacity(SHIP_PACK))} />
    </group>
  );
}
