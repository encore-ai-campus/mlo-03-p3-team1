import type { ZoneId } from '../../domain/types';
import type { Vec2 } from '../world/geometry';
import { NPC_RADIUS, NpcBrain, type BrainContext } from './NpcBrain';
import type { AgentView, NpcProfile, NpcSnapshot, PathFinder, TaskSource } from './types';

export const PLAYER_AGENT_RADIUS = 0.35;

/**
 * Owns every NPC brain and runs them against a shared view of moving agents (player first, it always
 * has right of way). Runs client-side in Milestone 1; the class has no rendering dependency so it can be
 * hosted by the authoritative game server in Phase 6.
 */
export class NpcManager {
  readonly brains: NpcBrain[];
  private readonly agents: AgentView[];
  private readonly ctx: BrainContext;

  constructor(
    profiles: NpcProfile[],
    nav: PathFinder,
    tasks: TaskSource,
    private readonly zoneAt: (p: Vec2) => ZoneId | null,
    random: () => number = Math.random,
  ) {
    this.brains = profiles.map((p, i) => new NpcBrain(p, i));
    this.agents = [
      { id: 'player', x: 1e6, z: 1e6, radius: PLAYER_AGENT_RADIUS, priority: -1 },
      ...this.brains.map((b) => ({ id: b.profile.code, x: b.pos.x, z: b.pos.z, radius: NPC_RADIUS, priority: b.priority })),
    ];
    this.ctx = { nav, tasks, agents: this.agents, random };
  }

  /** Pauses new work for every NPC (current tasks are finished). For automated checks of the player's work. */
  get holdWork(): boolean {
    return this.ctx.workHeld === true;
  }

  set holdWork(held: boolean) {
    this.ctx.workHeld = held;
  }

  update(dt: number, player: Vec2 | null): void {
    const step = Math.min(dt, 0.1);
    const playerAgent = this.agents[0];
    playerAgent.x = player ? player.x : 1e6;
    playerAgent.z = player ? player.z : 1e6;
    this.brains.forEach((brain, i) => {
      brain.tick(step, this.ctx);
      const agent = this.agents[i + 1];
      agent.x = brain.pos.x;
      agent.z = brain.pos.z;
    });
  }

  byCode(code: string): NpcBrain | undefined {
    return this.brains.find((b) => b.profile.code === code);
  }

  snapshots(): NpcSnapshot[] {
    return this.brains.map((b) => {
      const step = b.currentStep;
      return {
        code: b.profile.code,
        name: b.profile.name,
        job: b.profile.job,
        state: b.displayState,
        taskType: b.plan?.type ?? null,
        taskTitle: b.plan?.title ?? null,
        stepLabel: step?.label ?? null,
        zone: this.zoneAt(b.pos),
        x: b.pos.x,
        z: b.pos.z,
        completed: b.completed,
        carry: b.driver.carry,
      };
    });
  }
}
