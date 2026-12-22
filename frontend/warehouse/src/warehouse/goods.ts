import type { ProductCategory } from '../domain/types';
import type { KitInstance } from '../game/kit/KitModel';

/**
 * How goods are drawn on a kit pallet (1.5 m × 1.1 m, here with its long side along world z, the way
 * pallets sit in the racks). Each product category is packed as one kit unit model, laid out in a
 * grid and stacked layer by layer, so a pallet shows its quantity at a glance.
 */

export const PALLET_TOP = 0.17;

export interface UnitPack {
  /** Kit model id of one unit. */
  id: string;
  /** Centers across the pallet (world x) and along it (world z). */
  xs: number[];
  zs: number[];
  /** Layer height. */
  step: number;
  layers: number;
  /** Unit yaw. */
  ry: number;
}

export const PACKS = {
  carton: { id: 'carton', xs: [-0.27, 0.27], zs: [-0.46, 0, 0.46], step: 0.405, layers: 2, ry: 0 },
  cartonWhite: { id: 'cartonWhite', xs: [-0.22, 0.22], zs: [-0.44, 0, 0.44], step: 0.365, layers: 2, ry: 0 },
  cartonBand: { id: 'cartonBand', xs: [-0.25, 0.25], zs: [-0.5, 0, 0.5], step: 0.425, layers: 2, ry: 0 },
  bagBlue: { id: 'bag_blue', xs: [-0.37, 0, 0.37], zs: [-0.33, 0.33], step: 0.155, layers: 2, ry: Math.PI / 2 },
  bagOrange: { id: 'bag_orange', xs: [-0.37, 0, 0.37], zs: [-0.33, 0.33], step: 0.155, layers: 2, ry: Math.PI / 2 },
  canister: { id: 'canister', xs: [-0.36, 0.36], zs: [-0.5, 0, 0.5], step: 0.405, layers: 2, ry: 0 },
} satisfies Record<string, UnitPack>;

export type PackKey = keyof typeof PACKS;
export const PACK_KEYS = Object.keys(PACKS) as PackKey[];

/** Packing of each product category on the shelf (visual variety, like a real DC). */
export const CATEGORY_PACK: Record<ProductCategory, PackKey> = {
  SKINCARE: 'cartonWhite',
  SUNCARE: 'carton',
  MAKEUP: 'cartonBand',
  CLEANSING: 'bagBlue',
  BODYCARE: 'bagOrange',
  HAIRCARE: 'canister',
};

export const packCapacity = (pack: UnitPack) => pack.xs.length * pack.zs.length * pack.layers;

/** Positions of the first `count` units on a pallet whose top is at y (long side along z unless `alongX`). */
export function packUnits(pack: UnitPack, x: number, y: number, z: number, count: number, alongX = false): KitInstance[] {
  const out: KitInstance[] = [];
  const n = Math.min(count, packCapacity(pack));
  for (let i = 0; i < n; i += 1) {
    const perLayer = pack.xs.length * pack.zs.length;
    const layer = Math.floor(i / perLayer);
    const cell = i % perLayer;
    const a = pack.xs[cell % pack.xs.length];
    const b = pack.zs[Math.floor(cell / pack.xs.length)];
    const ry = pack.ry + (alongX ? Math.PI / 2 : 0) + (layer % 2 ? Math.PI : 0);
    out.push(alongX ? { x: x + b, y: y + layer * pack.step, z: z + a, ry } : { x: x + a, y: y + layer * pack.step, z: z + b, ry });
  }
  return out;
}
