import { describe, expect, it } from 'vitest';
import { NavGrid } from './NavGrid';

const bounds = { minX: 0, maxX: 20, minZ: 0, maxZ: 20 };
// A wall across the middle with a gap near the top (z 16..20 is open).
const wall = { minX: 9.5, maxX: 10.5, minZ: 0, maxZ: 16 };

function pathLength(from: { x: number; z: number }, path: { x: number; z: number }[]): number {
  let len = 0;
  let prev = from;
  for (const p of path) {
    len += Math.hypot(p.x - prev.x, p.z - prev.z);
    prev = p;
  }
  return len;
}

describe('NavGrid', () => {
  const grid = NavGrid.fromRects(bounds, 0.5, [wall], 0.45);

  it('marks inflated obstacles and borders as blocked', () => {
    expect(grid.isWalkable({ x: 10, z: 5 })).toBe(false);
    expect(grid.isWalkable({ x: 9.2, z: 5 })).toBe(false); // inside the 0.45 m inflation
    expect(grid.isWalkable({ x: 8, z: 5 })).toBe(true);
    expect(grid.isWalkable({ x: 0.1, z: 5 })).toBe(false); // border
    expect(grid.isWalkable({ x: -3, z: 5 })).toBe(false); // outside
  });

  it('uses a straight line when there is line of sight', () => {
    const path = grid.findPath({ x: 2, z: 2 }, { x: 8, z: 12 });
    expect(path).not.toBeNull();
    expect(path!.length).toBe(1);
  });

  it('routes around a wall through the gap and every waypoint is walkable', () => {
    const from = { x: 3, z: 3 };
    const to = { x: 17, z: 3 };
    expect(grid.lineOfSight(from, to)).toBe(false);
    const path = grid.findPath(from, to)!;
    expect(path).not.toBeNull();
    expect(path.length).toBeGreaterThan(1);
    expect(path.some((p) => p.z > 16)).toBe(true);
    let prev = from;
    for (const p of path) {
      expect(grid.isWalkable(p)).toBe(true);
      expect(grid.lineOfSight(prev, p)).toBe(true); // smoothing never cuts through the wall
      prev = p;
    }
    const last = path[path.length - 1];
    expect(Math.hypot(last.x - to.x, last.z - to.z)).toBeLessThan(0.5);
    // Detour is reasonable (straight line would be 14 m, via the gap about 30 m).
    expect(pathLength(from, path)).toBeLessThan(34);
  });

  it('snaps blocked goals to the nearest walkable cell', () => {
    const snapped = grid.nearestWalkable({ x: 10, z: 8 });
    expect(snapped).not.toBeNull();
    expect(grid.isWalkable(snapped!)).toBe(true);
    expect(Math.abs(snapped!.x - 10)).toBeLessThan(1.5);
  });

  it('returns null when the goal is unreachable', () => {
    const closed = NavGrid.fromRects(bounds, 0.5, [{ minX: 9.5, maxX: 10.5, minZ: 0, maxZ: 20 }], 0.45);
    expect(closed.findPath({ x: 3, z: 3 }, { x: 17, z: 3 })).toBeNull();
  });
});
