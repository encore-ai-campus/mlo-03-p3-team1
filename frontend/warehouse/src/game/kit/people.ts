import * as THREE from 'three';
import { kitTemplate } from './kitAssets';

/**
 * Animatable kit people. The kit's characters (참고/src/people.js) are a pill-shaped body with
 * detached hands and feet, exported as one static mesh per material. Here a person GLB is split back
 * into body / left hand / right hand / left foot / right foot by connected pieces, so the character
 * renderer can move hands and feet freely (walk, carry, pick, scan…).
 */

export type PersonVariant = 'workerA' | 'workerB' | 'merchA' | 'merchB' | 'driver';
export const PERSON_VARIANTS: PersonVariant[] = ['workerA', 'workerB', 'merchA', 'merchB', 'driver'];

/** Rest positions of the idle pose (kit people.js: hands at ±0.42, feet at ±0.16). */
export const BODY_BASE_Y = 0.3;
export const HAND_REST: [THREE.Vector3, THREE.Vector3] = [new THREE.Vector3(-0.42, 0.42, 0.1), new THREE.Vector3(0.42, 0.42, 0.1)];
export const FOOT_REST: [THREE.Vector3, THREE.Vector3] = [new THREE.Vector3(-0.16, 0, 0.12), new THREE.Vector3(0.16, 0, 0.12)];

export interface PersonPiece {
  geometry: THREE.BufferGeometry;
  material: THREE.Material;
  kind: string;
}

export interface PersonParts {
  /** Body, head, hat and labels; pivot at the body base (y = BODY_BASE_Y). */
  body: PersonPiece[];
  /** Pivot at the rest position of each hand / foot. */
  hands: [PersonPiece, PersonPiece];
  feet: [PersonPiece, PersonPiece];
}

/** Vertex-color swaps (sRGB hex → sRGB hex), e.g. the player's orange vest. */
export type Recolor = [number, number][];

function subset(src: THREE.BufferGeometry, tris: number[], offset: THREE.Vector3): THREE.BufferGeometry {
  const g = new THREE.BufferGeometry();
  for (const [name, attr] of Object.entries(src.attributes) as [string, THREE.BufferAttribute][]) {
    const size = attr.itemSize;
    const out = new Float32Array(tris.length * 3 * size);
    let o = 0;
    for (const t of tris)
      for (let v = 0; v < 3; v += 1) {
        const i = t * 3 + v;
        for (let c = 0; c < size; c += 1) out[o++] = attr.getComponent(i, c);
      }
    g.setAttribute(name, new THREE.BufferAttribute(out, size));
  }
  g.translate(-offset.x, -offset.y, -offset.z);
  return g;
}

/** Groups the triangles of a non-indexed mesh into pieces that share vertex positions. */
function pieces(geo: THREE.BufferGeometry): number[][] {
  const pos = geo.attributes.position;
  const triCount = pos.count / 3;
  const parent = Array.from({ length: triCount }, (_, i) => i);
  const find = (i: number): number => {
    while (parent[i] !== i) {
      parent[i] = parent[parent[i]];
      i = parent[i];
    }
    return i;
  };
  const owner = new Map<string, number>();
  for (let i = 0; i < pos.count; i += 1) {
    const key = `${pos.getX(i).toFixed(4)},${pos.getY(i).toFixed(4)},${pos.getZ(i).toFixed(4)}`;
    const tri = Math.floor(i / 3);
    const prev = owner.get(key);
    if (prev === undefined) owner.set(key, tri);
    else parent[find(tri)] = find(prev);
  }
  const groups = new Map<number, number[]>();
  for (let t = 0; t < triCount; t += 1) {
    const r = find(t);
    const list = groups.get(r) ?? [];
    list.push(t);
    groups.set(r, list);
  }
  return [...groups.values()];
}

function recolor(geo: THREE.BufferGeometry, swaps: Recolor): void {
  const color = geo.attributes.color as THREE.BufferAttribute | undefined;
  if (!color || !swaps.length) return;
  const pairs = swaps.map(([from, to]) => [new THREE.Color(from), new THREE.Color(to)] as const);
  const c = new THREE.Color();
  for (let i = 0; i < color.count; i += 1) {
    c.setRGB(color.getX(i), color.getY(i), color.getZ(i));
    for (const [from, to] of pairs) {
      if (Math.abs(c.r - from.r) + Math.abs(c.g - from.g) + Math.abs(c.b - from.b) < 0.03) {
        color.setXYZ(i, to.r, to.g, to.b);
        break;
      }
    }
  }
}

const cache = new Map<string, PersonParts>();

export function personParts(variant: PersonVariant, swaps: Recolor = []): PersonParts {
  const key = `${variant}|${swaps.map((s) => s.join('>')).join(',')}`;
  const hit = cache.get(key);
  if (hit) return hit;

  const template = kitTemplate(variant);
  const paint = template.parts.find((p) => p.kind === 'paint');
  if (!paint) throw new Error(`${variant} has no paint mesh`);
  const geo = paint.geometry.index ? paint.geometry.toNonIndexed() : paint.geometry;
  const pos = geo.attributes.position;

  const body: number[] = [];
  const hand: [number[], number[]] = [[], []];
  const foot: [number[], number[]] = [[], []];
  for (const piece of pieces(geo)) {
    let x = 0;
    let y = 0;
    for (const t of piece)
      for (let v = 0; v < 3; v += 1) {
        x += pos.getX(t * 3 + v);
        y += pos.getY(t * 3 + v);
      }
    x /= piece.length * 3;
    y /= piece.length * 3;
    const side = x < 0 ? 0 : 1;
    if (y < 0.2) foot[side].push(...piece);
    else if (y < 0.6 && Math.abs(x) > 0.33) hand[side].push(...piece);
    else body.push(...piece);
  }

  const material = paint.material;
  const bodyOffset = new THREE.Vector3(0, BODY_BASE_Y, 0);
  const bodyGeo = subset(geo, body, bodyOffset);
  recolor(bodyGeo, swaps);
  const parts: PersonParts = {
    body: [
      { geometry: bodyGeo, material, kind: 'paint' },
      ...template.parts
        .filter((p) => p.kind !== 'paint')
        .map((p) => ({ geometry: p.geometry.clone().translate(0, -BODY_BASE_Y, 0), material: p.material, kind: p.kind })),
    ],
    hands: [0, 1].map((s) => ({ geometry: subset(geo, hand[s], HAND_REST[s]), material, kind: 'paint' })) as [PersonPiece, PersonPiece],
    feet: [0, 1].map((s) => ({ geometry: subset(geo, foot[s], FOOT_REST[s]), material, kind: 'paint' })) as [PersonPiece, PersonPiece],
  };
  cache.set(key, parts);
  return parts;
}
