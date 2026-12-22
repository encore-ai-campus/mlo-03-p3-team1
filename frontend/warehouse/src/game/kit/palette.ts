import * as THREE from 'three';

/**
 * Colors and materials of the low-poly kit (참고/src/lib.js). Kit GLBs and the models built here with
 * `KitBuilder` share these materials: one vertex-colored "paint" material for nearly everything, so a
 * whole hall of props merges into a handful of draw calls.
 */
export const C = {
  white: 0xeceef1,
  panel: 0xdfe2e6,
  light: 0xb9bdc4,
  grey: 0x8f949c,
  mid: 0x6d727b,
  dark: 0x474b53,
  black: 0x2a2c32,
  floor: 0xa9adb0,
  floorMark: 0x95a0b0,
  concrete: 0xa3a6aa,
  blue: 0x1f66b4,
  frame: 0x1b5aa6,
  sky: 0x4f93d6,
  barrel: 0x2c6fba,
  navy: 0x1d3f73,
  yellow: 0xf3dc12,
  safety: 0xf0bd1c,
  orange: 0xf2582a,
  red: 0xbf4d3c,
  container: 0xa5473b,
  containerDark: 0x84372e,
  wood: 0xb9723d,
  woodDark: 0x9a5a2f,
  crate: 0xb27c46,
  crateDark: 0x8f6035,
  carton: 0xdcc65c,
  cartonDark: 0xc0a845,
  tarp: 0xe8da8d,
  green: 0x5b9147,
  greenDark: 0x487838,
  brick: 0xcb655b,
  brickDark: 0xb0524a,
  skin: 0xb9bcc7,
  hair: 0x9c4f27,
  brown: 0x7a4527,
  vest: 0x86cf55,
  teal: 0x2f9d7c,
  tealGlass: 0x3a8fb3,
  pink: 0xe4606f,
  cream: 0xf0e3a0,
  lamp: 0xfff3d0,
  amber: 0xffb52e,
  headlight: 0xfff8e6,
  redLight: 0xff5a3c,
} as const;

export type KitMaterialKind = 'paint' | 'cloth' | 'gloss' | 'glow' | 'glass' | 'decal';

const std = (o: THREE.MeshStandardMaterialParameters) => new THREE.MeshStandardMaterial({ metalness: 0, roughness: 0.85, ...o });

/** Shared materials (same parameters as the kit's MAT). Decal materials stay per model: each GLB has its own label atlas. */
export const KIT_MAT: Record<Exclude<KitMaterialKind, 'decal'>, THREE.Material> = {
  paint: std({ name: 'paint', vertexColors: true }),
  cloth: std({ name: 'cloth', vertexColors: true, side: THREE.DoubleSide }),
  gloss: std({ name: 'gloss', vertexColors: true, roughness: 0.18 }),
  glow: new THREE.MeshBasicMaterial({ name: 'glow', vertexColors: true }),
  glass: std({ name: 'glass', color: 0x59bfe0, transparent: true, opacity: 0.5, roughness: 0.1, side: THREE.DoubleSide, depthWrite: false }),
};

/** Kit decal look: drawn over the surface it sits on, never hiding what is behind it. */
export function prepareDecalMaterial(material: THREE.Material): THREE.Material {
  const m = material as THREE.MeshStandardMaterial;
  m.transparent = true;
  m.depthWrite = false;
  m.polygonOffset = true;
  m.polygonOffsetFactor = -2;
  m.polygonOffsetUnits = -2;
  m.metalness = 0;
  m.roughness = 0.85;
  if (m.map) m.map.colorSpace = THREE.SRGBColorSpace;
  return m;
}

/** Shadow flags of a kit mesh by material kind (the kit's own rule). */
export const castsShadow = (kind: string) => kind === 'paint' || kind === 'cloth' || kind === 'gloss';
export const receivesShadow = (kind: string) => kind !== 'glow';
