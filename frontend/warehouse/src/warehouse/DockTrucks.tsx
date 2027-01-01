import { useFrame } from '@react-three/fiber';
import { useMemo, useRef, useState } from 'react';
import * as THREE from 'three';
import { getCenter } from '../center';
import type { DockedTruck } from '../center/CenterOperations';
import { KitAt, KitInstances, type KitInstance } from '../game/kit/KitModel';
import { PROPS, type Prop } from '../game/world/layout';
import { PACKS, PALLET_TOP, packCapacity, packUnits } from './goods';

/** How far out in the yard a truck appears and disappears (m). */
const DRIVE = 45;
const TRUCKS = PROPS.filter((p) => p.kind === 'truck');
const PALLETS = PROPS.filter((p) => p.id.startsWith('inbound-pallet-'));
const PER_PALLET = packCapacity(PACKS.carton);

/** 0 = at the dock, 1 = out of sight: brakes while backing up, accelerates while leaving. */
function distanceOut(truck: DockedTruck): number {
  if (truck.phase === 'docked') return 0;
  return truck.phase === 'arriving' ? (1 - truck.progress) ** 2 : truck.progress ** 2;
}

function DockTruck({ prop }: { prop: Prop }) {
  const group = useRef<THREE.Group>(null);
  const open = useRef<THREE.Group>(null);
  const closed = useRef<THREE.Group>(null);
  const dock = prop.id.replace('truck-', '');
  useFrame(() => {
    const truck = getCenter()?.trucks().find((t) => t.dock === dock);
    if (!group.current || !open.current || !closed.current) return;
    group.current.visible = !!truck;
    if (!truck) return;
    group.current.position.x = Math.sign(prop.x) * DRIVE * distanceOut(truck);
    open.current.visible = truck.phase === 'docked';
    closed.current.visible = truck.phase !== 'docked';
  });
  return (
    <group ref={group} visible={false}>
      <group ref={open}>
        <KitAt id="truckOpen" x={prop.x} z={prop.z} y={prop.y} rot={prop.rot} />
      </group>
      <group ref={closed}>
        <KitAt id="truck" x={prop.x} z={prop.z} y={prop.y} rot={prop.rot} />
      </group>
    </group>
  );
}

/** Boxes still to be unloaded per inbound dock. */
function readUnloading(): Record<string, number> {
  const out: Record<string, number> = {};
  for (const t of getCenter()?.trucks() ?? []) if (t.transfer && t.direction === 'in' && t.phase === 'docked') out[t.dock] = t.transfer.boxes.filter((b) => !b.unloaded).length;
  return out;
}

/** Connected mode: trucks that come and go with the transfers and the real orders, and the boxes waiting on the inbound pallets. */
export function DockTrucks() {
  const [boxes, setBoxes] = useState<Record<string, number>>({});
  const acc = useRef(0);
  useFrame((_, dt) => {
    acc.current += dt;
    if (acc.current < 0.5) return;
    acc.current = 0;
    const next = readUnloading();
    if (JSON.stringify(next) !== JSON.stringify(boxes)) setBoxes(next);
  });
  const cartons = useMemo(() => {
    const items: KitInstance[] = [];
    for (const p of PALLETS) {
      const second = p.id.endsWith('-b');
      const waiting = boxes[p.id.replace('inbound-pallet-', '').slice(0, -2)] ?? 0;
      items.push(...packUnits(PACKS.carton, p.x, PALLET_TOP, p.z, Math.max(0, waiting - (second ? PER_PALLET : 0))));
    }
    return items;
  }, [boxes]);
  return (
    <group>
      {TRUCKS.map((p) => (
        <DockTruck key={p.id} prop={p} />
      ))}
      <KitInstances id="carton" items={cartons} capacity={PALLETS.length * PER_PALLET} />
    </group>
  );
}
