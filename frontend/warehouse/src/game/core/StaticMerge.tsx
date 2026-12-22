import { useLayoutEffect, useRef, type ReactNode } from 'react';
import * as THREE from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

/**
 * Draw-call reducer for static scenery. After its children mount, every plain mesh below it is baked
 * into one merged mesh per (material, shadow flags) and hidden. Hundreds of low-poly boxes that share
 * cached materials become a few dozen draw calls. Instanced meshes, and anything marked
 * `userData.dynamic = true`, are left alone. Children must not move after mount.
 */
export function StaticMerge({ children }: { children: ReactNode }) {
  const root = useRef<THREE.Group>(null);

  useLayoutEffect(() => {
    const group = root.current;
    if (!group) return;
    group.updateWorldMatrix(true, true);
    const toLocal = new THREE.Matrix4().copy(group.matrixWorld).invert();
    const buckets = new Map<string, { material: THREE.Material; cast: boolean; receive: boolean; geometries: THREE.BufferGeometry[] }>();
    const hidden: THREE.Mesh[] = [];
    const m = new THREE.Matrix4();

    group.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (!mesh.isMesh || (mesh as THREE.InstancedMesh).isInstancedMesh || mesh.userData.dynamic || Array.isArray(mesh.material)) return;
      if (!mesh.visible) return;
      const material = mesh.material as THREE.Material;
      const key = `${material.uuid}|${mesh.castShadow ? 1 : 0}${mesh.receiveShadow ? 1 : 0}`;
      let bucket = buckets.get(key);
      if (!bucket) {
        bucket = { material, cast: mesh.castShadow, receive: mesh.receiveShadow, geometries: [] };
        buckets.set(key, bucket);
      }
      // Every geometry of a bucket must carry the same attributes: vertex colors for vertex-colored
      // (kit) materials, uvs for textured ones.
      const wantsColor = (material as THREE.MeshStandardMaterial).vertexColors === true;
      const wantsUv = !!(material as THREE.MeshStandardMaterial).map;
      let g = mesh.geometry.index ? mesh.geometry.toNonIndexed() : mesh.geometry.clone();
      for (const name of Object.keys(g.attributes)) {
        const keep = name === 'position' || name === 'normal' || (name === 'uv' && wantsUv) || (name === 'color' && wantsColor);
        if (!keep) g.deleteAttribute(name);
      }
      if (wantsUv && !g.attributes.uv) g = withZeroUv(g);
      if (wantsColor && !g.attributes.color) g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(g.attributes.position.count * 3).fill(1), 3));
      g.applyMatrix4(m.multiplyMatrices(toLocal, mesh.matrixWorld));
      bucket.geometries.push(g);
      hidden.push(mesh);
    });

    const merged = new THREE.Group();
    merged.name = 'static-merged';
    for (const b of buckets.values()) {
      const geometry = mergeGeometries(b.geometries, false);
      b.geometries.forEach((g) => g.dispose());
      if (!geometry) continue;
      geometry.computeBoundingSphere();
      const mesh = new THREE.Mesh(geometry, b.material);
      mesh.castShadow = b.cast;
      mesh.receiveShadow = b.receive;
      mesh.matrixAutoUpdate = false;
      merged.add(mesh);
    }
    for (const mesh of hidden) mesh.visible = false;
    group.add(merged);

    return () => {
      group.remove(merged);
      merged.children.forEach((c) => (c as THREE.Mesh).geometry.dispose());
      for (const mesh of hidden) mesh.visible = true;
    };
  }, []);

  return <group ref={root}>{children}</group>;
}

function withZeroUv(g: THREE.BufferGeometry): THREE.BufferGeometry {
  g.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(g.attributes.position.count * 2), 2));
  return g;
}
