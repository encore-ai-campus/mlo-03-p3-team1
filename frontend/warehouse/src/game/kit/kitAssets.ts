import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import type { BuiltParts } from './builder';
import manifest from './kit-assets.json';
import { castsShadow, KIT_MAT, prepareDecalMaterial, receivesShadow } from './palette';

/**
 * Model registry. Every 3D model of the game comes from here:
 *  - the low-poly kit's GLB files (참고/glb → public/kit, listed in kit-assets.json), loaded once at start;
 *  - models the kit does not have, built in the kit's style by `registerKitModel` builders (custom.ts).
 * A template is shared geometry + material per material kind; scenes clone meshes, never geometry.
 */

export interface KitPart {
  /** Material kind: paint, cloth, gloss, glow, glass or decal. */
  kind: string;
  geometry: THREE.BufferGeometry;
  material: THREE.Material;
}

export interface KitTemplate {
  id: string;
  parts: KitPart[];
  /** Local bounds (meters). */
  box: THREE.Box3;
}

const templates = new Map<string, KitTemplate>();
const builders = new Map<string, () => BuiltParts>();
let loading: Promise<void> | null = null;
let loaded = false;

export const KIT_IDS: string[] = Object.values(manifest.assets).flat();

/** Registers a model built in code (in the kit's style); it is built the first time it is used. */
export function registerKitModel(id: string, build: () => BuiltParts): void {
  if (KIT_IDS.includes(id)) throw new Error(`kit model ${id} already comes from the kit`);
  builders.set(id, build);
}

function templateFromParts(id: string, parts: KitPart[]): KitTemplate {
  const box = new THREE.Box3();
  for (const p of parts) {
    p.geometry.computeBoundingBox();
    box.union(p.geometry.boundingBox!);
  }
  return { id, parts, box };
}

function templateFromBuilt(id: string, built: BuiltParts): KitTemplate {
  const parts = (Object.entries(built) as [keyof typeof KIT_MAT, THREE.BufferGeometry][]).map(([kind, geometry]) => ({ kind, geometry, material: KIT_MAT[kind] }));
  return templateFromParts(id, parts);
}

function templateFromScene(id: string, scene: THREE.Object3D): KitTemplate {
  scene.updateMatrixWorld(true);
  const parts: KitPart[] = [];
  scene.traverse((o) => {
    const mesh = o as THREE.Mesh;
    if (!mesh.isMesh) return;
    const source = mesh.material as THREE.Material;
    const kind = source.name || 'paint';
    const geometry = mesh.geometry.clone().applyMatrix4(mesh.matrixWorld);
    const material = kind in KIT_MAT ? KIT_MAT[kind as keyof typeof KIT_MAT] : kind === 'decal' ? prepareDecalMaterial(source) : source;
    parts.push({ kind, geometry, material });
  });
  return templateFromParts(id, parts);
}

/** Loads every kit GLB listed in kit-assets.json. Resolves once; later calls share the same promise. */
export function loadKit(
  onProgress?: (done: number, total: number) => void,
  modelUrl = (category: string, id: string) => `${import.meta.env.BASE_URL}kit/${category}/${id}.glb`,
): Promise<void> {
  if (!loading) {
    loading = (async () => {
      const loader = new GLTFLoader();
      const jobs = Object.entries(manifest.assets).flatMap(([category, ids]) => ids.map((id) => ({ category, id })));
      let done = 0;
      await Promise.all(
        jobs.map(async ({ category, id }) => {
          const gltf = await loader.loadAsync(modelUrl(category, id));
          templates.set(id, templateFromScene(id, gltf.scene));
          done += 1;
          onProgress?.(done, jobs.length);
        }),
      );
      loaded = true;
    })();
  }
  return loading;
}

export const kitLoaded = () => loaded;

export function hasKitModel(id: string): boolean {
  return templates.has(id) || builders.has(id);
}

export function kitTemplate(id: string): KitTemplate {
  let t = templates.get(id);
  if (t) return t;
  const build = builders.get(id);
  if (!build) throw new Error(KIT_IDS.includes(id) ? `kit model ${id} is not loaded yet` : `unknown kit model ${id}`);
  t = templateFromBuilt(id, build());
  templates.set(id, t);
  return t;
}

export interface KitObjectOptions {
  cast?: boolean;
  receive?: boolean;
}

/** New meshes (shared geometry / material) for one model. */
export function kitObject(id: string, { cast = true, receive = true }: KitObjectOptions = {}): THREE.Group {
  const t = kitTemplate(id);
  const group = new THREE.Group();
  group.name = id;
  for (const p of t.parts) {
    const mesh = new THREE.Mesh(p.geometry, p.material);
    mesh.name = `${id}_${p.kind}`;
    mesh.castShadow = cast && castsShadow(p.kind);
    mesh.receiveShadow = receive && receivesShadow(p.kind);
    group.add(mesh);
  }
  return group;
}

/**
 * Model origin that puts the model's footprint (its rotated bounding box) centered on (x, z): layout
 * props are described by footprint, while kit models have their own origin (a truck's is near its cab).
 */
export function footprintOrigin(id: string, x: number, z: number, rotY: number): { x: number; z: number } {
  const { box } = kitTemplate(id);
  const cx = (box.min.x + box.max.x) / 2;
  const cz = (box.min.z + box.max.z) / 2;
  const cos = Math.cos(rotY);
  const sin = Math.sin(rotY);
  return { x: x - (cx * cos + cz * sin), z: z - (-cx * sin + cz * cos) };
}
