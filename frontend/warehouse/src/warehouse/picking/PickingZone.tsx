import { useMemo } from 'react';
import { useStore } from 'zustand';
import { Kit, KitInstances, type KitInstance } from '../../game/kit/KitModel';
import { PICK_GRID } from '../../game/world/layoutData';
import { PICK_SHELVES, SLOTS } from '../../game/world/racks';
import { localWms } from '../../mock/localWms';
import { ZoneProps } from '../ZoneProps';

const PICK_SLOTS = SLOTS.filter((s) => s.kind === 'PICK');
/** Two open kit cartons form the pick face of each 1.5 m location. */
const FACE = [-0.36, 0.36];
/** Retail packs heaped in the open cartons, up to this many per location. */
const MAX_PACKS = 8;

/** Picking zone (D): forward pick shelves P01–P06 (kit-style, blue beams) with open cartons per location. */
export function PickingZone() {
  return (
    <group>
      {PICK_SHELVES.map((r) => (
        <Kit key={r.id} id="pickShelf" position={[r.x, 0, r.z]} />
      ))}
      <PickFaces />
      <ZoneProps zone="PICKING" />
    </group>
  );
}

function PickFaces() {
  const inventory = useStore(localWms, (s) => s.inventory);
  const boxes = useMemo<KitInstance[]>(() => PICK_SLOTS.flatMap((slot) => FACE.map((dz) => ({ x: slot.x, y: slot.deckY, z: slot.z + dz, ry: Math.PI / 2 }))), []);
  const packs = useMemo(() => {
    const out: KitInstance[] = [];
    for (const slot of PICK_SLOTS) {
      const qty = inventory[slot.code]?.quantity ?? 0;
      const n = qty > 0 ? Math.max(1, Math.ceil((qty / PICK_GRID.capacity) * MAX_PACKS)) : 0;
      for (let i = 0; i < n; i += 1) {
        const dz = FACE[i % 2] + ((i >> 1) % 2 ? 0.12 : -0.12);
        const layer = Math.floor(i / 4);
        out.push({ x: slot.x + (layer ? 0.06 : -0.06), y: slot.deckY + 0.3 + layer * 0.085, z: slot.z + dz, ry: (i * 0.7) % 1.2 });
      }
    }
    return out;
  }, [inventory]);
  return (
    <group>
      <KitInstances id="cartonOpenWhite" items={boxes} capacity={boxes.length} cast={false} />
      <KitInstances id="packSmall" items={packs} capacity={PICK_SLOTS.length * MAX_PACKS} cast={false} />
    </group>
  );
}
