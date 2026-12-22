import { useMemo } from 'react';
import { useStore } from 'zustand';
import { Kit, KitInstances, type KitInstance } from '../../game/kit/KitModel';
import { STORAGE_RACKS, SLOTS, RACK_GUARD } from '../../game/world/racks';
import { STORAGE_GRID } from '../../game/world/layoutData';
import { localWms } from '../../mock/localWms';
import { CATEGORY_PACK, PACKS, PACK_KEYS, PALLET_TOP, packCapacity, packUnits, type PackKey } from '../goods';
import { ZoneProps } from '../ZoneProps';

const STORAGE_SLOTS = SLOTS.filter((s) => s.kind === 'STORAGE');

/**
 * Storage zone (C): 20 racks × 5 levels × 4 bays = 400 locations, in kit-style selective racks. Every
 * stocked location holds a kit pallet with unit loads on it; the number of units follows the quantity
 * (PRD §11), so the racks are a live picture of the inventory snapshot.
 */
export function StorageZone() {
  return (
    <group>
      {STORAGE_RACKS.map((r) => (
        <group key={r.id} position={[r.x, 0, r.z]}>
          <Kit id="storageRack" />
          {/* Yellow end guards (kit guardFoot) protecting both rack ends from pallet trucks. */}
          <Kit id="guardFoot" position={[0, 0, -r.length / 2 - RACK_GUARD + 0.12]} />
          <Kit id="guardFoot" position={[0, 0, r.length / 2 + RACK_GUARD - 0.12]} />
        </group>
      ))}
      <StorageGoods />
      <ZoneProps zone="STORAGE" />
    </group>
  );
}

function StorageGoods() {
  const inventory = useStore(localWms, (s) => s.inventory);
  const products = useStore(localWms, (s) => s.products);

  const { pallets, units } = useMemo(() => {
    const palletItems: KitInstance[] = [];
    const byPack = Object.fromEntries(PACK_KEYS.map((k) => [k, [] as KitInstance[]])) as Record<PackKey, KitInstance[]>;
    for (const slot of STORAGE_SLOTS) {
      const record = inventory[slot.code];
      if (!record || record.quantity <= 0) continue;
      const key = CATEGORY_PACK[products[record.sku]?.category ?? 'SUNCARE'] ?? 'carton';
      const pack = PACKS[key];
      const count = Math.max(1, Math.ceil((record.quantity / STORAGE_GRID.capacity) * packCapacity(pack)));
      palletItems.push({ x: slot.x, y: slot.deckY, z: slot.z, ry: Math.PI / 2 });
      byPack[key].push(...packUnits(pack, slot.x, slot.deckY + PALLET_TOP, slot.z, count));
    }
    return { pallets: palletItems, units: byPack };
  }, [inventory, products]);

  return (
    <group>
      {/* Goods inside the racks receive shadows but do not cast them (the rack frames do): halves the shadow pass. */}
      <KitInstances id="rackPallet" items={pallets} capacity={STORAGE_SLOTS.length} cast={false} />
      {PACK_KEYS.map((key) => (
        <KitInstances key={key} id={PACKS[key].id} items={units[key]} capacity={STORAGE_SLOTS.length * packCapacity(PACKS[key])} cast={false} />
      ))}
    </group>
  );
}
