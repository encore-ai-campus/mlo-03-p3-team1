import type { NpcSeed } from '../domain/types';
import { LocalTaskSource } from '../mock/localTaskSource';
import { localWms } from '../mock/localWms';
import { useGameStore } from '../state/gameStore';
import { LocalPlayerPort } from '../wms/playerPort';
import type { NavGrid } from './navigation/NavGrid';
import { getNavGrid } from './navigation/navigation';
import { NpcManager } from './npc/NpcManager';
import type { NpcProfile, TaskSource } from './npc/types';
import { ScoreKeeper } from './score/scoreKeeper';
import { PlayerWork } from './work/PlayerWork';
import type { Vec2 } from './world/geometry';
import { SPOTS, zoneAt } from './world/layout';

/** The player's worker code (a seeded user until authentication exists). */
export const PLAYER_CODE = 'WORKER-001';

/** The five Milestone 1 jobs, in seed order (one NPC each by default). */
const HOME_BY_JOB: Record<string, Vec2> = {
  RECEIVING: SPOTS.receivingHome,
  PUTAWAY: SPOTS.putawayHome,
  FORKLIFT: SPOTS.forkliftHome,
  PICKING: SPOTS.pickingHome,
  SHIPPING: SPOTS.shippingHome,
  MANAGER: SPOTS.managerHome,
};

export interface GameServices {
  npcManager: NpcManager;
  taskSource: TaskSource;
  playerWork: PlayerWork;
  /** The player's score (jobs, mini-games, balance). */
  score: ScoreKeeper;
}

let services: GameServices | null = null;

/** Picks which NPC seeds to spawn: milestone-1 NPCs first, then the rest of the PRD's 30 up to `count`. */
export function selectNpcs(seeds: NpcSeed[], count: number): NpcSeed[] {
  const ordered = [...seeds.filter((s) => s.milestone === 1), ...seeds.filter((s) => s.milestone !== 1)];
  return ordered.slice(0, Math.max(0, Math.min(count, ordered.length)));
}

/** NPC profiles with their home spots (packing NPCs own a station, same-job NPCs are spread out). */
export function buildNpcProfiles(seeds: NpcSeed[], npcCount: number, stations: { assignStation(npcCode: string): Vec2 }, nav: NavGrid): NpcProfile[] {
  const sameJobCount: Record<string, number> = {};
  return selectNpcs(seeds, npcCount).map((seed) => {
    const nth = (sameJobCount[seed.job] = (sameJobCount[seed.job] ?? -1) + 1);
    let home = seed.job === 'PACKING' ? stations.assignStation(seed.npcCode) : HOME_BY_JOB[seed.job];
    if (seed.job !== 'PACKING' && nth > 0) {
      // Spread NPCs that share a job around the job's waiting spot.
      const angle = nth * 2.1;
      home = nav.nearestWalkable({ x: home.x + Math.cos(angle) * 1.6, z: home.z + Math.sin(angle) * 1.6 }) ?? home;
    }
    return { code: seed.npcCode, name: seed.name, job: seed.job, movementSpeed: seed.movementSpeed, workSpeed: seed.workSpeed, restTendency: seed.restTendency, persona: seed.persona, home };
  });
}

export function initGameServices(seeds: NpcSeed[], npcCount: number): GameServices {
  const nav = getNavGrid();
  const taskSource = new LocalTaskSource(localWms);
  const profiles = buildNpcProfiles(seeds, npcCount, taskSource, nav);
  const port = new LocalPlayerPort(localWms, taskSource, PLAYER_CODE);
  const score = new ScoreKeeper();
  const playerWork = new PlayerWork(localWms, port, { actor: PLAYER_CODE, onDuty: () => useGameStore.getState().worker.checkedIn, onEvent: score.onWork });
  services = { npcManager: new NpcManager(profiles, nav, taskSource, zoneAt), taskSource, playerWork, score };
  return services;
}

export function getGameServices(): GameServices {
  if (!services) throw new Error('Game services are not initialised yet');
  return services;
}

export function hasGameServices(): boolean {
  return services !== null;
}
