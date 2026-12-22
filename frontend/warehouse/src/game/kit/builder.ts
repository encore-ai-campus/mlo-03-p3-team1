import * as THREE from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import type { KitMaterialKind } from './palette';

/**
 * TypeScript port of the kit's shape builder (참고/src/lib.js `Builder`): flat-shaded, vertex-colored
 * boxes, cylinders, beams and lathes merged per material. The game builds the models the kit does not
 * have (5-level racks, packing tables, office furniture…) with it, so they look like the kit's GLBs and
 * share their materials.
 */

export type Hex = number;
/** Color per triangle from its centroid (kit convention). */
export type ColorFn = (x: number, y: number, z: number, tri: number) => Hex;
export type Pt = [number, number, number];
type ShapeKind = Exclude<KitMaterialKind, 'decal'>;

const COLORED = new Set<ShapeKind>(['paint', 'cloth', 'gloss', 'glow']);
const _c = new THREE.Color();
const V = (p: Pt) => new THREE.Vector3(p[0], p[1], p[2]);

export function xf(x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0, s = 1): THREE.Matrix4 {
  return new THREE.Matrix4().compose(
    new THREE.Vector3(x, y, z),
    new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, ry, rz, 'YXZ')),
    new THREE.Vector3(s, s, s),
  );
}

/** Built geometry per material kind (positions, flat normals, vertex colors). */
export type BuiltParts = Partial<Record<ShapeKind, THREE.BufferGeometry>>;

export class KitBuilder {
  private m = new THREE.Matrix4();
  private readonly parts: Record<ShapeKind, THREE.BufferGeometry[]> = { paint: [], cloth: [], gloss: [], glow: [], glass: [] };

  /** Runs `fn` in a moved / rotated frame. */
  at(x: number, y: number, z: number, ry: number, fn: (b: KitBuilder) => void, rx = 0, rz = 0, s = 1): this {
    const old = this.m;
    this.m = old.clone().multiply(xf(x, y, z, rx, ry, rz, s));
    fn(this);
    this.m = old;
    return this;
  }

  add(geo: THREE.BufferGeometry, color: Hex | ColorFn | null, mat: THREE.Matrix4 | null = null, kind: ShapeKind = 'paint'): this {
    const g = geo.index ? geo.toNonIndexed() : geo.clone();
    geo.dispose();
    g.clearGroups();
    for (const k of Object.keys(g.attributes)) if (k !== 'position') g.deleteAttribute(k);
    const p = g.attributes.position;
    if (COLORED.has(kind)) {
      const arr = new Float32Array(p.count * 3);
      for (let i = 0; i < p.count; i += 3) {
        let hex = color ?? 0xffffff;
        if (typeof color === 'function') {
          hex = color((p.getX(i) + p.getX(i + 1) + p.getX(i + 2)) / 3, (p.getY(i) + p.getY(i + 1) + p.getY(i + 2)) / 3, (p.getZ(i) + p.getZ(i + 1) + p.getZ(i + 2)) / 3, i / 3);
        }
        _c.set(hex as Hex);
        for (let k = 0; k < 3; k += 1) _c.toArray(arr, (i + k) * 3);
      }
      g.setAttribute('color', new THREE.BufferAttribute(arr, 3));
    }
    g.applyMatrix4(mat ? this.m.clone().multiply(mat) : this.m);
    g.computeVertexNormals();
    this.parts[kind].push(g);
    return this;
  }

  box(w: number, h: number, d: number, color: Hex | ColorFn | null, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0, kind: ShapeKind = 'paint'): this {
    return this.add(new THREE.BoxGeometry(w, h, d), color, xf(x, y, z, rx, ry, rz), kind);
  }

  /** Box standing on y (bottom face at y). */
  slab(w: number, h: number, d: number, color: Hex | ColorFn, x: number, y: number, z: number, kind: ShapeKind = 'paint'): this {
    return this.box(w, h, d, color, x, y + h / 2, z, 0, 0, 0, kind);
  }

  cyl(rt: number, rb: number, h: number, seg: number, color: Hex | ColorFn | null, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0, kind: ShapeKind = 'paint', open = false): this {
    return this.add(new THREE.CylinderGeometry(rt, rb, h, seg, 1, open), color, xf(x, y, z, rx, ry, rz), kind);
  }

  tris(points: Pt[], color: Hex | ColorFn | null, kind: ShapeKind = 'paint'): this {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(points.flat()), 3));
    return this.add(g, color, null, kind);
  }

  quad(a: Pt, b: Pt, c: Pt, d: Pt, color: Hex | ColorFn | null, kind: ShapeKind = 'paint'): this {
    return this.tris([a, b, c, a, c, d], color, kind);
  }

  /** Square-section bar joining two points. */
  beam(p: Pt, q: Pt, w: number, h: number, color: Hex, kind: ShapeKind = 'paint'): this {
    const a = V(p);
    const b = V(q);
    const dir = b.clone().sub(a);
    const len = dir.length();
    dir.normalize();
    const up = Math.abs(dir.y) > 0.99 ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 1, 0);
    const x = new THREE.Vector3().crossVectors(up, dir).normalize();
    const y = new THREE.Vector3().crossVectors(dir, x);
    const m = new THREE.Matrix4().makeBasis(x, y, dir).setPosition(a.add(b).multiplyScalar(0.5));
    return this.add(new THREE.BoxGeometry(w, h, len), color, m, kind);
  }

  /** Round tube through points. */
  tube(pts: Pt[], r: number, color: Hex, seg = 6): this {
    for (let i = 0; i < pts.length - 1; i += 1) {
      const a = V(pts[i]);
      const b = V(pts[i + 1]);
      const dir = b.clone().sub(a);
      const len = dir.length();
      const q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.normalize());
      const m = new THREE.Matrix4().compose(a.add(b).multiplyScalar(0.5), q, new THREE.Vector3(1, 1, 1));
      this.add(new THREE.CylinderGeometry(r, r, len + r * 0.8, seg), color, m);
    }
    return this;
  }

  /** Body of revolution from [radius, height] pairs, bottom to top. */
  lathe(profile: [number, number][], seg: number, color: Hex | ColorFn, kind: ShapeKind = 'paint', caps = true): this {
    const off = Math.PI / seg;
    const rings: Pt[][] = profile.map(([r, y]) =>
      Array.from({ length: seg }, (_, i) => {
        const a = off + (i / seg) * Math.PI * 2;
        return [r * Math.sin(a), y, r * Math.cos(a)] as Pt;
      }),
    );
    const out: Pt[] = [];
    const push = (a: Pt, b: Pt, c: Pt) => {
      if (V(b).sub(V(a)).cross(V(c).sub(V(a))).lengthSq() > 1e-14) out.push(a, b, c);
    };
    for (let i = 0; i < rings.length - 1; i += 1)
      for (let j = 0; j < seg; j += 1) {
        const k = (j + 1) % seg;
        const r = rings[i];
        const s = rings[i + 1];
        push(r[j], r[k], s[k]);
        push(r[j], s[k], s[j]);
      }
    if (caps)
      for (let j = 1; j < seg - 1; j += 1) {
        const r = rings[0];
        const s = rings[rings.length - 1];
        push(r[0], r[j + 1], r[j]);
        push(s[0], s[j], s[j + 1]);
      }
    return this.tris(out, color, kind);
  }

  /** Diagonal hazard stripes on a plate (L × W in the local XY plane). */
  stripes(L: number, W: number, n: number, colA: Hex, colB: Hex, x: number, y: number, z: number, rx = 0, ry = 0, rz = 0): this {
    const old = this.m;
    this.m = old.clone().multiply(xf(x, y, z, rx, ry, rz));
    const s = L / n;
    const sl = Math.min(W * 0.6, s);
    const clampX = (v: number) => Math.max(-L / 2, Math.min(L / 2, v));
    this.quad([-L / 2, -W / 2, 0], [L / 2, -W / 2, 0], [L / 2, W / 2, 0], [-L / 2, W / 2, 0], colB);
    for (let i = 0; i < n; i += 1) {
      const a = -L / 2 + i * s;
      this.quad([clampX(a), -W / 2, 0.003], [clampX(a + s / 2), -W / 2, 0.003], [clampX(a + s / 2 + sl), W / 2, 0.003], [clampX(a + sl), W / 2, 0.003], colA);
    }
    this.m = old;
    return this;
  }

  /** Merges everything into one geometry per material kind. */
  build(): BuiltParts {
    const out: BuiltParts = {};
    for (const [kind, list] of Object.entries(this.parts) as [ShapeKind, THREE.BufferGeometry[]][]) {
      if (!list.length) continue;
      const merged = mergeGeometries(list, false);
      list.forEach((g) => g.dispose());
      if (merged) out[kind] = merged;
    }
    return out;
  }
}
