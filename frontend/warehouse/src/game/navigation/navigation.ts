import { boxRect } from '../world/geometry';
import { OBSTACLES } from '../world/layout';
import { BOUNDS } from '../world/layoutData';
import { NavGrid } from './NavGrid';

export const NAV_CELL = 0.5;
/** Agent radius used to inflate obstacles (capsule radius 0.3 + clearance). */
export const NAV_AGENT_RADIUS = 0.45;

let grid: NavGrid | null = null;

/** Lazily built navigation grid for the whole warehouse floor. */
export function getNavGrid(): NavGrid {
  if (!grid) {
    grid = NavGrid.fromRects(
      BOUNDS,
      NAV_CELL,
      OBSTACLES.map((o) => boxRect(o.box)),
      NAV_AGENT_RADIUS,
    );
  }
  return grid;
}
