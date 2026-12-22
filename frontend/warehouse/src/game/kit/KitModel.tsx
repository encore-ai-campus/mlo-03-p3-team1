import { useLayoutEffect, useMemo, useRef } from 'react';
import * as THREE from 'three';
import { footprintOrigin, kitObject, kitTemplate } from './kitAssets';
import { castsShadow, receivesShadow } from './palette';

type V3 = [number, number, number];

interface KitProps {
  id: string;
  position?: V3;
  rotationY?: number;
  /** Extra rotation (radians, applied as Euler YXZ together with rotationY). */
  rotationX?: number;
  rotationZ?: number;
  scale?: number | V3;
  cast?: boolean;
  receive?: boolean;
}

/** One kit model (meshes share the template's geometry; StaticMerge can bake it). */
export function Kit({ id, position = [0, 0, 0], rotationY = 0, rotationX = 0, rotationZ = 0, scale = 1, cast = true, receive = true }: KitProps) {
  const object = useMemo(() => kitObject(id, { cast, receive }), [id, cast, receive]);
  return <primitive object={object} position={position} rotation={[rotationX, rotationY, rotationZ, 'YXZ']} scale={scale} />;
}

/** A kit model placed by footprint center (see footprintOrigin). */
export function KitAt({ id, x, z, y = 0, rot = 0, ...rest }: { id: string; x: number; z: number; y?: number; rot?: number } & Omit<KitProps, 'id' | 'position' | 'rotationY'>) {
  const o = footprintOrigin(id, x, z, rot);
  return <Kit id={id} position={[o.x, y, o.z]} rotationY={rot} {...rest} />;
}

export interface KitInstance {
  x: number;
  y: number;
  z: number;
  ry?: number;
  /** Uniform scale, or per axis. */
  s?: number | V3;
}

const _m = new THREE.Matrix4();
const _q = new THREE.Quaternion();
const _p = new THREE.Vector3();
const _s = new THREE.Vector3();
const _e = new THREE.Euler();

export function writeInstances(meshes: (THREE.InstancedMesh | null)[], items: KitInstance[]): void {
  items.forEach((it, i) => {
    _q.setFromEuler(_e.set(0, it.ry ?? 0, 0));
    const s = it.s ?? 1;
    if (typeof s === 'number') _s.set(s, s, s);
    else _s.set(s[0], s[1], s[2]);
    _m.compose(_p.set(it.x, it.y, it.z), _q, _s);
    for (const mesh of meshes) mesh?.setMatrixAt(i, _m);
  });
  for (const mesh of meshes) {
    if (!mesh) continue;
    mesh.count = items.length;
    mesh.instanceMatrix.needsUpdate = true;
    mesh.computeBoundingSphere();
  }
}

/**
 * Many copies of one kit model in one draw call per material (goods on racks, cartons on conveyors).
 * Re-writes the instance matrices whenever `items` changes.
 */
export function KitInstances({ id, items, capacity, cast = true, receive = true }: { id: string; items: KitInstance[]; capacity: number; cast?: boolean; receive?: boolean }) {
  const template = kitTemplate(id);
  const refs = useRef<(THREE.InstancedMesh | null)[]>([]);
  useLayoutEffect(() => {
    writeInstances(refs.current, items.slice(0, capacity));
  }, [items, capacity]);
  return (
    <group>
      {template.parts.map((p, i) => (
        <instancedMesh
          key={`${id}-${p.kind}-${capacity}`}
          ref={(m) => {
            refs.current[i] = m;
          }}
          args={[p.geometry, p.material, capacity]}
          castShadow={cast && castsShadow(p.kind)}
          receiveShadow={receive && receivesShadow(p.kind)}
          frustumCulled={false}
        />
      ))}
    </group>
  );
}
