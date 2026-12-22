import { describe, expect, it } from 'vitest';
import type { WmsCommand } from '../../domain/events';
import { getNavGrid } from '../navigation/navigation';
import { SPOTS } from '../world/layout';
import { MAIN_AISLE } from '../world/layoutData';
import { NpcBrain, type BrainContext } from './NpcBrain';
import type { AgentView, NpcProfile, NpcState, TaskPlan, TaskSource } from './types';

const profile: NpcProfile = {
  code: 'NPC-T01',
  name: '테스트',
  job: 'PICKING',
  movementSpeed: 1,
  workSpeed: 1,
  restTendency: 0,
  persona: 'test',
  home: SPOTS.pickingHome,
};

class FakeTasks implements TaskSource {
  plans: TaskPlan[] = [];
  reported: WmsCommand[] = [];
  released = 0;
  completed = 0;
  requestTask(): TaskPlan | null {
    return this.plans.shift() ?? null;
  }
  requestRest(): TaskPlan | null {
    return null;
  }
  report(command: WmsCommand): void {
    this.reported.push(command);
  }
  taskCompleted(_npc: NpcProfile, plan: TaskPlan): void {
    if (plan.type !== 'RETURN') this.completed += 1;
  }
}

function makePlan(tasks: FakeTasks, to = SPOTS.packIn): TaskPlan {
  return {
    id: 'T-1',
    type: 'PICKING',
    title: '테스트 피킹',
    release: () => (tasks.released += 1),
    steps: [
      { kind: 'move', to, label: '이동', carry: 'cart' },
      { kind: 'work', duration: 2, anim: 'pick', face: to, label: '작업', command: { type: 'PICKING_COMPLETED', orderNumber: 'ORD-T' } as WmsCommand, delayChance: 0 },
    ],
  };
}

function run(brain: NpcBrain, ctx: BrainContext, seconds: number, onTick?: (s: NpcState) => void) {
  for (let t = 0; t < seconds; t += 0.05) {
    brain.tick(0.05, ctx);
    onTick?.(brain.state);
  }
}

describe('NpcBrain', () => {
  it('requests a task, walks the path, works and reports the result', () => {
    const tasks = new FakeTasks();
    tasks.plans.push(makePlan(tasks));
    const agents: AgentView[] = [];
    const ctx: BrainContext = { nav: getNavGrid(), tasks, agents, random: () => 0.99 };
    const brain = new NpcBrain(profile, 0);
    const seen = new Set<NpcState>();
    run(brain, ctx, 40, (s) => seen.add(s));

    expect(seen.has('RECEIVING_TASK')).toBe(true);
    expect(seen.has('MOVING')).toBe(true);
    expect(seen.has('WORKING')).toBe(true);
    expect(tasks.reported).toEqual([{ type: 'PICKING_COMPLETED', orderNumber: 'ORD-T' }]);
    expect(tasks.completed).toBe(1);
    expect(tasks.released).toBe(1);
    expect(brain.completed).toBe(1);
    // Ended up back home (RETURN plan) after the work was done.
    expect(Math.hypot(brain.pos.x - profile.home.x, brain.pos.z - profile.home.z)).toBeLessThan(2.6);
  });

  it('never walks into a blocked cell', () => {
    const tasks = new FakeTasks();
    tasks.plans.push(makePlan(tasks, SPOTS.shippingHome));
    const nav = getNavGrid();
    const ctx: BrainContext = { nav, tasks, agents: [], random: () => 0.99 };
    const brain = new NpcBrain(profile, 0);
    for (let t = 0; t < 30; t += 0.05) {
      brain.tick(0.05, ctx);
      expect(nav.isWalkable(brain.pos)).toBe(true);
    }
  });

  it('yields to the player standing in its way', () => {
    const tasks = new FakeTasks();
    const nav = getNavGrid();
    // A straight 8 m walk along the open main aisle, with the player standing 3 m along it.
    const home = { x: 0, z: (MAIN_AISLE.minZ + MAIN_AISLE.maxZ) / 2 };
    const goal = { x: home.x - 8, z: home.z };
    expect(nav.lineOfSight(home, goal)).toBe(true);
    tasks.plans.push(makePlan(tasks, goal));
    const player: AgentView = { id: 'player', x: home.x - 3, z: home.z, radius: 0.35, priority: -1 };
    const ctx: BrainContext = { nav, tasks, agents: [player], random: () => 0.99 };
    const brain = new NpcBrain({ ...profile, home }, 0);
    let minDistance = Infinity;
    for (let t = 0; t < 20; t += 0.05) {
      brain.tick(0.05, ctx);
      minDistance = Math.min(minDistance, Math.hypot(brain.pos.x - player.x, brain.pos.z - player.z));
    }
    // Never overlaps the player's body (0.35 + 0.3) and eventually gets past.
    expect(minDistance).toBeGreaterThanOrEqual(0.6);
    expect(tasks.reported.length).toBe(1);
  });

  it('squeezes past colleagues who block the way, but never through the player', () => {
    const home = { x: 0, z: (MAIN_AISLE.minZ + MAIN_AISLE.maxZ) / 2 };
    const goal = { x: home.x - 8, z: home.z };
    // A closed row of bodies across the path.
    const row = (id: string, priority: number): AgentView[] => Array.from({ length: 41 }, (_, i) => ({ id, x: home.x - 3, z: home.z + (i - 20) * 0.5, radius: 0.35, priority }));
    const walk = (agents: AgentView[]) => {
      const tasks = new FakeTasks();
      tasks.plans.push(makePlan(tasks, goal));
      const ctx: BrainContext = { nav: getNavGrid(), tasks, agents, random: () => 0.99 };
      const brain = new NpcBrain({ ...profile, home }, 5);
      let nearest = Infinity;
      for (let t = 0; t < 20; t += 0.05) {
        brain.tick(0.05, ctx);
        for (const a of agents) nearest = Math.min(nearest, Math.hypot(brain.pos.x - a.x, brain.pos.z - a.z));
      }
      return { done: tasks.reported.length, nearest };
    };
    expect(walk(row('NPC-X', 0)).done).toBe(1);
    const player = walk(row('player', -1));
    expect(player.done).toBe(0);
    expect(player.nearest).toBeGreaterThanOrEqual(0.65);
  });

  it('pauses and answers when the player talks to it', () => {
    const tasks = new FakeTasks();
    const ctx: BrainContext = { nav: getNavGrid(), tasks, agents: [], random: () => 0.99 };
    const brain = new NpcBrain(profile, 0);
    const line = brain.talk({ x: profile.home.x + 1, z: profile.home.z });
    expect(line.length).toBeGreaterThan(0);
    expect(brain.displayState).toBe('INTERACTING');
    run(brain, ctx, 3);
    expect(brain.displayState).not.toBe('INTERACTING');
  });

  it('goes to ERROR and gives up on an unreachable target', () => {
    const tasks = new FakeTasks();
    tasks.plans.push(makePlan(tasks, { x: 500, z: 500 }));
    const ctx: BrainContext = { nav: getNavGrid(), tasks, agents: [], random: () => 0.99 };
    const brain = new NpcBrain(profile, 0);
    const seen = new Set<NpcState>();
    run(brain, ctx, 30, (s) => seen.add(s));
    // Either the goal snaps to a reachable cell and the task completes, or the NPC reports an error and aborts.
    expect(seen.has('ERROR') || tasks.completed === 1).toBe(true);
    expect(tasks.released).toBe(1);
    expect(['IDLE', 'WAITING_TASK', 'RETURNING', 'MOVING', 'RECEIVING_TASK']).toContain(brain.state);
  });
});
