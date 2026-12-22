import { findCenter } from './center/centers';

const params = typeof window !== 'undefined' ? new URLSearchParams(window.location.search) : new URLSearchParams();

const clamp = (v: number, min: number, max: number) => Math.min(max, Math.max(min, v));

/** Every NPC in src/data/seed/npcs.json. */
const MAX_NPCS = 41;
const npcParam = Number(params.get('npcs'));

export const config = {
  /** One NPC per job of the main flow plus a manager; `?npcs=30` loads the PRD §15 crew for performance tests, `?npcs=41` everyone. */
  npcCount: Number.isFinite(npcParam) && params.has('npcs') ? clamp(Math.round(npcParam), 0, MAX_NPCS) : 6,
  /** Connected mode: the distribution center this tab runs (`?center=DC-01`); null = free play. */
  center: findCenter(params.get('center')),
  /** Exposes window.__VW__ for automated browser checks. */
  debug: import.meta.env.DEV || params.has('debug'),
  /** Work steps come with mini-games; `?minigames=off` plays them as plain timed actions. */
  minigames: params.get('minigames') !== 'off',
  /** Lower shadow/DPR settings (`?quality=low`). */
  lowQuality: params.get('quality') === 'low',
};
