import type { WmsCommand } from '../../domain/events';
import type { NpcJob, ZoneId } from '../../domain/types';
import type { AnimName, CarryKind } from '../character/animation';
import type { Vec2 } from '../world/geometry';

/** PRD §6.3 NPC states. TASK_COMPLETE is transient: the brain goes straight to RETURNING / IDLE. */
export type NpcState =
  | 'IDLE'
  | 'WAITING_TASK'
  | 'RECEIVING_TASK'
  | 'MOVING'
  | 'INTERACTING'
  | 'WORKING'
  | 'RETURNING'
  | 'RESTING'
  | 'ERROR';

export const NPC_STATE_LABEL: Record<NpcState, string> = {
  IDLE: '대기',
  WAITING_TASK: '작업 대기',
  RECEIVING_TASK: '작업 수신',
  MOVING: '이동 중',
  INTERACTING: '대화 중',
  WORKING: '작업 중',
  RETURNING: '복귀 중',
  RESTING: '휴식',
  ERROR: '오류',
};

export interface NpcProfile {
  code: string;
  name: string;
  job: NpcJob;
  movementSpeed: number;
  workSpeed: number;
  restTendency: number;
  persona: string;
  home: Vec2;
}

export type TaskType = 'INBOUND_RECEIVE' | 'PUTAWAY' | 'PICKING' | 'PACKING' | 'SHIPPING' | 'PATROL' | 'REST' | 'RETURN';

export const TASK_TYPE_LABEL: Record<TaskType, string> = {
  INBOUND_RECEIVE: '입고 검수',
  PUTAWAY: '적치',
  PICKING: '피킹',
  PACKING: '포장',
  SHIPPING: '출고',
  PATROL: '현장 순회',
  REST: '휴식',
  RETURN: '복귀',
};

interface StepBase {
  label: string;
  /** Item carried from this step on (undefined keeps the current one, null drops it). */
  carry?: CarryKind;
}

export type TaskStep =
  | (StepBase & { kind: 'move'; to: Vec2 })
  | (StepBase & {
      kind: 'work';
      duration: number;
      anim: AnimName;
      face?: Vec2;
      /** Business command reported when the step finishes. */
      command?: WmsCommand;
      /** Chance (0..1) that this step is delayed (personality). */
      delayChance?: number;
    })
  | (StepBase & { kind: 'sit'; seat: Vec2; approach: Vec2; face: Vec2; duration: number });

export interface TaskPlan {
  id: string;
  type: TaskType;
  title: string;
  steps: TaskStep[];
  /** Releases reservations (seats, cartons, orders...) when the plan ends or is aborted. */
  release?: () => void;
  /** True once the work is gone from the WMS: the NPC drops it at once. */
  canceled?: () => boolean;
}

/** Where tasks come from and where finished work is reported (local simulation now, WMS backend later). */
export interface TaskSource {
  requestTask(npc: NpcProfile, at: Vec2): TaskPlan | null;
  /** True while work for this NPC is on its way (API mode prefetch): it waits instead of walking home. */
  isPending?(npc: NpcProfile): boolean;
  requestRest(npc: NpcProfile): TaskPlan | null;
  report(command: WmsCommand, npc: NpcProfile): void;
  taskStarted?(npc: NpcProfile, plan: TaskPlan): void;
  taskCompleted?(npc: NpcProfile, plan: TaskPlan): void;
}

export interface PathFinder {
  findPath(from: Vec2, to: Vec2): Vec2[] | null;
  isWalkable(p: Vec2): boolean;
  lineOfSight(a: Vec2, b: Vec2): boolean;
}

/** Another moving body the NPC must avoid. Lower priority value = right of way. */
export interface AgentView {
  id: string;
  x: number;
  z: number;
  radius: number;
  priority: number;
}

export interface NpcSnapshot {
  code: string;
  name: string;
  job: NpcJob;
  state: NpcState;
  taskType: TaskType | null;
  taskTitle: string | null;
  stepLabel: string | null;
  zone: ZoneId | null;
  x: number;
  z: number;
  completed: number;
  carry: CarryKind;
}
