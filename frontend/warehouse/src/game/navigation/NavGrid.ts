import type { Rect, Vec2 } from '../world/geometry';

/**
 * Occupancy-grid navigation (PRD §6.5 "NavMesh 기반 경로 탐색" — Milestone 1 implementation).
 *
 * The warehouse is made of axis-aligned boxes, so a 0.5 m grid with obstacles inflated by the agent
 * radius gives the same walkable area as a navmesh. A* (8-connected, no corner cutting) finds the path,
 * then line-of-sight string pulling removes the grid staircase. The class is pure TypeScript so the same
 * code can run in a Node game server later (see docs/NPC_AI.md).
 */
export class NavGrid {
  readonly cols: number;
  readonly rows: number;
  readonly blocked: Uint8Array;

  constructor(
    readonly bounds: Rect,
    readonly cell: number,
  ) {
    this.cols = Math.ceil((bounds.maxX - bounds.minX) / cell);
    this.rows = Math.ceil((bounds.maxZ - bounds.minZ) / cell);
    this.blocked = new Uint8Array(this.cols * this.rows);
  }

  static fromRects(bounds: Rect, cell: number, obstacles: Rect[], inflate: number): NavGrid {
    const grid = new NavGrid(bounds, cell);
    for (const r of obstacles) grid.blockRect(r, inflate);
    // Keep agents off the outer border as well.
    grid.blockRect({ minX: bounds.minX - 1, maxX: bounds.minX, minZ: bounds.minZ - 1, maxZ: bounds.maxZ + 1 }, inflate);
    grid.blockRect({ minX: bounds.maxX, maxX: bounds.maxX + 1, minZ: bounds.minZ - 1, maxZ: bounds.maxZ + 1 }, inflate);
    grid.blockRect({ minX: bounds.minX - 1, maxX: bounds.maxX + 1, minZ: bounds.minZ - 1, maxZ: bounds.minZ }, inflate);
    grid.blockRect({ minX: bounds.minX - 1, maxX: bounds.maxX + 1, minZ: bounds.maxZ, maxZ: bounds.maxZ + 1 }, inflate);
    return grid;
  }

  /** Marks every cell whose center lies inside the rect grown by `inflate`. */
  blockRect(r: Rect, inflate = 0): void {
    const minX = r.minX - inflate;
    const maxX = r.maxX + inflate;
    const minZ = r.minZ - inflate;
    const maxZ = r.maxZ + inflate;
    const c0 = Math.max(0, Math.ceil((minX - this.bounds.minX) / this.cell - 0.5));
    const c1 = Math.min(this.cols - 1, Math.floor((maxX - this.bounds.minX) / this.cell - 0.5));
    const r0 = Math.max(0, Math.ceil((minZ - this.bounds.minZ) / this.cell - 0.5));
    const r1 = Math.min(this.rows - 1, Math.floor((maxZ - this.bounds.minZ) / this.cell - 0.5));
    for (let row = r0; row <= r1; row += 1) {
      this.blocked.fill(1, row * this.cols + c0, row * this.cols + c1 + 1);
    }
  }

  colOf(x: number): number {
    return Math.floor((x - this.bounds.minX) / this.cell);
  }

  rowOf(z: number): number {
    return Math.floor((z - this.bounds.minZ) / this.cell);
  }

  centerOf(index: number): Vec2 {
    const col = index % this.cols;
    const row = (index - col) / this.cols;
    return { x: this.bounds.minX + (col + 0.5) * this.cell, z: this.bounds.minZ + (row + 0.5) * this.cell };
  }

  indexOf(p: Vec2): number {
    const col = this.colOf(p.x);
    const row = this.rowOf(p.z);
    if (col < 0 || row < 0 || col >= this.cols || row >= this.rows) return -1;
    return row * this.cols + col;
  }

  isWalkable(p: Vec2): boolean {
    const i = this.indexOf(p);
    return i >= 0 && this.blocked[i] === 0;
  }

  /** Closest walkable cell center (ring search), or null if none within `maxRadius` meters. */
  nearestWalkable(p: Vec2, maxRadius = 6): Vec2 | null {
    if (this.isWalkable(p)) return { x: p.x, z: p.z };
    const c0 = this.colOf(p.x);
    const r0 = this.rowOf(p.z);
    const maxRing = Math.ceil(maxRadius / this.cell);
    let best: Vec2 | null = null;
    let bestD = Infinity;
    for (let ring = 1; ring <= maxRing; ring += 1) {
      for (let dr = -ring; dr <= ring; dr += 1) {
        for (let dc = -ring; dc <= ring; dc += 1) {
          if (Math.abs(dr) !== ring && Math.abs(dc) !== ring) continue;
          const col = c0 + dc;
          const row = r0 + dr;
          if (col < 0 || row < 0 || col >= this.cols || row >= this.rows) continue;
          const idx = row * this.cols + col;
          if (this.blocked[idx]) continue;
          const c = this.centerOf(idx);
          const d = Math.hypot(c.x - p.x, c.z - p.z);
          if (d < bestD) {
            bestD = d;
            best = c;
          }
        }
      }
      if (best) return best;
    }
    return null;
  }

  private blockedAt(col: number, row: number): boolean {
    return col < 0 || row < 0 || col >= this.cols || row >= this.rows || this.blocked[row * this.cols + col] === 1;
  }

  /**
   * True when the straight segment a→b only crosses walkable cells. Exact grid traversal
   * (Amanatides & Woo): every cell the segment touches is checked, so a path never clips the corner of
   * a blocked cell. Passing exactly through a cell corner counts both side cells (conservative).
   */
  lineOfSight(a: Vec2, b: Vec2): boolean {
    const x0 = (a.x - this.bounds.minX) / this.cell;
    const z0 = (a.z - this.bounds.minZ) / this.cell;
    const x1 = (b.x - this.bounds.minX) / this.cell;
    const z1 = (b.z - this.bounds.minZ) / this.cell;
    let col = Math.floor(x0);
    let row = Math.floor(z0);
    const endCol = Math.floor(x1);
    const endRow = Math.floor(z1);
    if (this.blockedAt(col, row) || this.blockedAt(endCol, endRow)) return false;
    const dx = x1 - x0;
    const dz = z1 - z0;
    const stepC = Math.sign(dx);
    const stepR = Math.sign(dz);
    const tDeltaX = dx !== 0 ? Math.abs(1 / dx) : Infinity;
    const tDeltaZ = dz !== 0 ? Math.abs(1 / dz) : Infinity;
    let tMaxX = dx > 0 ? (col + 1 - x0) * tDeltaX : dx < 0 ? (x0 - col) * tDeltaX : Infinity;
    let tMaxZ = dz > 0 ? (row + 1 - z0) * tDeltaZ : dz < 0 ? (z0 - row) * tDeltaZ : Infinity;
    let guard = Math.abs(endCol - col) + Math.abs(endRow - row) + 2;
    while ((col !== endCol || row !== endRow) && guard-- > 0) {
      if (Math.abs(tMaxX - tMaxZ) < 1e-9) {
        if (this.blockedAt(col + stepC, row) || this.blockedAt(col, row + stepR)) return false;
        col += stepC;
        row += stepR;
        tMaxX += tDeltaX;
        tMaxZ += tDeltaZ;
      } else if (tMaxX < tMaxZ) {
        col += stepC;
        tMaxX += tDeltaX;
      } else {
        row += stepR;
        tMaxZ += tDeltaZ;
      }
      if (this.blockedAt(col, row)) return false;
    }
    return true;
  }

  /**
   * Path from `from` to `to` as world points (excluding the start). The goal is snapped to the nearest
   * walkable cell when it lies inside an inflated obstacle. Returns null when unreachable.
   */
  findPath(from: Vec2, to: Vec2): Vec2[] | null {
    const start = this.nearestWalkable(from, 3);
    const goal = this.nearestWalkable(to, 4);
    if (!start || !goal) return null;
    if (this.lineOfSight(start, goal)) return [goal];

    const s = this.indexOf(start);
    const g = this.indexOf(goal);
    const n = this.cols * this.rows;
    const gScore = new Float32Array(n).fill(Infinity);
    const came = new Int32Array(n).fill(-1);
    const closed = new Uint8Array(n);
    const heap = new MinHeap(n);
    const gc = g % this.cols;
    const gr = (g - gc) / this.cols;
    const h = (i: number) => {
      const c = i % this.cols;
      const r = (i - c) / this.cols;
      const dx = Math.abs(c - gc);
      const dz = Math.abs(r - gr);
      return (Math.max(dx, dz) + (Math.SQRT2 - 1) * Math.min(dx, dz)) * 1.001;
    };
    gScore[s] = 0;
    heap.push(s, h(s));
    const DIRS: [number, number, number][] = [
      [1, 0, 1],
      [-1, 0, 1],
      [0, 1, 1],
      [0, -1, 1],
      [1, 1, Math.SQRT2],
      [1, -1, Math.SQRT2],
      [-1, 1, Math.SQRT2],
      [-1, -1, Math.SQRT2],
    ];
    let found = false;
    while (heap.size > 0) {
      const cur = heap.pop();
      if (cur === g) {
        found = true;
        break;
      }
      if (closed[cur]) continue;
      closed[cur] = 1;
      const cc = cur % this.cols;
      const cr = (cur - cc) / this.cols;
      for (const [dc, dr, cost] of DIRS) {
        const nc = cc + dc;
        const nr = cr + dr;
        if (nc < 0 || nr < 0 || nc >= this.cols || nr >= this.rows) continue;
        const ni = nr * this.cols + nc;
        if (this.blocked[ni] || closed[ni]) continue;
        // No corner cutting through blocked cells.
        if (dc !== 0 && dr !== 0 && (this.blocked[cr * this.cols + nc] || this.blocked[nr * this.cols + cc])) continue;
        const tentative = gScore[cur] + cost;
        if (tentative < gScore[ni]) {
          gScore[ni] = tentative;
          came[ni] = cur;
          heap.push(ni, tentative + h(ni));
        }
      }
    }
    if (!found) return null;

    const cells: Vec2[] = [];
    for (let i = g; i !== -1 && i !== s; i = came[i]) cells.push(this.centerOf(i));
    cells.reverse();
    cells[cells.length - 1] = goal;
    return this.smooth(start, cells);
  }

  /** Greedy string pulling: keep only the waypoints needed to preserve line of sight. */
  private smooth(start: Vec2, cells: Vec2[]): Vec2[] {
    const out: Vec2[] = [];
    let anchor = start;
    let i = 0;
    while (i < cells.length) {
      let j = cells.length - 1;
      while (j > i && !this.lineOfSight(anchor, cells[j])) j -= 1;
      out.push(cells[j]);
      anchor = cells[j];
      i = j + 1;
    }
    return out;
  }
}

/** Binary min-heap keyed by priority, storing cell indices. Stale entries are skipped by the caller. */
class MinHeap {
  private items: Int32Array;
  private prio: Float32Array;
  size = 0;

  constructor(capacity: number) {
    this.items = new Int32Array(capacity * 2);
    this.prio = new Float32Array(capacity * 2);
  }

  push(item: number, priority: number): void {
    if (this.size >= this.items.length) {
      const items = new Int32Array(this.items.length * 2);
      const prio = new Float32Array(this.prio.length * 2);
      items.set(this.items);
      prio.set(this.prio);
      this.items = items;
      this.prio = prio;
    }
    let i = this.size;
    this.size += 1;
    while (i > 0) {
      const parent = (i - 1) >> 1;
      if (this.prio[parent] <= priority) break;
      this.items[i] = this.items[parent];
      this.prio[i] = this.prio[parent];
      i = parent;
    }
    this.items[i] = item;
    this.prio[i] = priority;
  }

  pop(): number {
    const top = this.items[0];
    this.size -= 1;
    if (this.size > 0) {
      const item = this.items[this.size];
      const priority = this.prio[this.size];
      let i = 0;
      for (;;) {
        const l = i * 2 + 1;
        const r = l + 1;
        let m = i;
        let mp = priority;
        if (l < this.size && this.prio[l] < mp) {
          m = l;
          mp = this.prio[l];
        }
        if (r < this.size && this.prio[r] < mp) m = r;
        if (m === i) break;
        this.items[i] = this.items[m];
        this.prio[i] = this.prio[m];
        i = m;
      }
      this.items[i] = item;
      this.prio[i] = priority;
    }
    return top;
  }
}
