import { useFrame } from '@react-three/fiber';
import { useEffect, useMemo, useRef } from 'react';
import * as THREE from 'three';
import { kitTemplate } from '../kit/kitAssets';
import { castsShadow } from '../kit/palette';
import { CONVEYOR_SPEED, CONVEYOR_TOP, conveyorBus, pointOnRoute, type ConveyorItem } from '../world/conveyors';

const MAX_ITEMS = 80;
/** Kit model per conveyor item kind: inbound cartons are kraft boxes, parcels are white mailer boxes. */
const MODEL: Record<ConveyorItem['kind'], { id: string; scale: number }> = {
  carton: { id: 'carton', scale: 0.9 },
  parcel: { id: 'cartonWhite', scale: 0.8 },
};
const KINDS = Object.keys(MODEL) as ConveyorItem['kind'][];

/** Cartons/parcels riding the kit roller conveyors, spawned by the simulation (see conveyorBus). */
export function ConveyorItems() {
  const items = useRef<ConveyorItem[]>([]);
  const meshes = useRef<Record<string, (THREE.InstancedMesh | null)[]>>({ carton: [], parcel: [] });
  useEffect(
    () =>
      conveyorBus.subscribe((item) => {
        items.current.push(item);
        if (items.current.length > MAX_ITEMS) items.current.shift();
      }),
    [],
  );
  const tmp = useMemo(() => ({ m: new THREE.Matrix4(), q: new THREE.Quaternion(), p: new THREE.Vector3(), s: new THREE.Vector3(), e: new THREE.Euler() }), []);
  useFrame(() => {
    const now = Date.now() / 1000;
    items.current = items.current.filter((it) => (now - it.startedAt) * CONVEYOR_SPEED < it.length);
    const counts: Record<string, number> = { carton: 0, parcel: 0 };
    for (const it of items.current) {
      const d = (now - it.startedAt) * CONVEYOR_SPEED;
      const pt = pointOnRoute(it.route, d);
      const ahead = pointOnRoute(it.route, d + 0.05);
      const yaw = Math.atan2(ahead.x - pt.x, ahead.z - pt.z);
      const s = MODEL[it.kind].scale;
      tmp.m.compose(tmp.p.set(pt.x, CONVEYOR_TOP, pt.z), tmp.q.setFromEuler(tmp.e.set(0, yaw, 0)), tmp.s.set(s, s, s));
      const i = counts[it.kind]++;
      for (const mesh of meshes.current[it.kind]) mesh?.setMatrixAt(i, tmp.m);
    }
    for (const kind of KINDS)
      for (const mesh of meshes.current[kind]) {
        if (!mesh) continue;
        mesh.count = counts[kind];
        mesh.instanceMatrix.needsUpdate = true;
      }
  });
  return (
    <group>
      {KINDS.map((kind) =>
        kitTemplate(MODEL[kind].id).parts.map((p, i) => (
          <instancedMesh
            key={`${kind}-${i}`}
            ref={(m) => {
              meshes.current[kind][i] = m;
              if (m) m.count = 0;
            }}
            args={[p.geometry, p.material, MAX_ITEMS]}
            castShadow={castsShadow(p.kind)}
            frustumCulled={false}
          />
        )),
      )}
    </group>
  );
}
