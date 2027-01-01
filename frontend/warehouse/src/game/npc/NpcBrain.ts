import { JOB_META } from '../../domain/types';
import { createAnimDriver, locomotionAnim, type AnimDriver } from '../character/animation';
import { dist, headingTo, type Vec2 } from '../world/geometry';
import type { AgentView, NpcProfile, NpcState, PathFinder, TaskPlan, TaskSource, TaskStep } from './types';

/** Base NPC walking speed in m/s (scaled by each NPC's movementSpeed). */
export const NPC_WALK_SPEED = 1.9;
export const NPC_RADIUS = 0.3;
/** Arrival tolerance when the exact destination is occupied by another agent. */
const ARRIVE_CROWDED = 1.8;
/** Blocked this long by colleagues, an NPC squeezes past them for a moment: crowds in narrow aisles never lock up. */
const SQUEEZE_AFTER = 3;
const SQUEEZE_SECONDS = 2;

export interface BrainContext {
  nav: PathFinder;
  tasks: TaskSource;
  agents: AgentView[];
  random: () => number;
  /** While set, idle NPCs take no new work (they finish what they hold). Used by automated checks. */
  workHeld?: boolean;
}

interface Interrupt {
  remaining: number;
  face: Vec2;
}

/**
 * Active-AI NPC worker (PRD §6): a finite state machine that requests warehouse tasks, walks the
 * navigation grid, performs timed work steps and reports the business result to its TaskSource.
 * It is renderer-agnostic: the 3D layer only reads `pos`, `heading`, `driver` and `speech`.
 */
export class NpcBrain {
  state: NpcState = 'IDLE';
  pos: Vec2;
  heading = 0;
  readonly driver: AnimDriver = createAnimDriver();
  plan: TaskPlan | null = null;
  stepIndex = 0;
  completed = 0;
  fatigue = 0;
  speech: { text: string; until: number } | null = null;
  /** Remaining/total time of the current timed step (for UI progress). */
  timer = 0;
  stepDuration = 0;

  private path: Vec2[] = [];
  private pathIndex = 0;
  private clock = 0;
  private interrupt: Interrupt | null = null;
  private blockedTime = 0;
  private saidExcuseMe = false;
  private errorRetries = 0;
  private lastReplan = -Infinity;
  private squeezeUntil = -Infinity;

  constructor(
    readonly profile: NpcProfile,
    /** Right-of-way order among agents: lower value wins. */
    readonly priority: number,
    start?: Vec2,
  ) {
    this.pos = { ...(start ?? profile.home) };
    this.timer = 0.5 + (priority % 5) * 0.4;
  }

  get displayState(): NpcState {
    return this.interrupt ? 'INTERACTING' : this.state;
  }

  get currentStep(): TaskStep | null {
    return this.plan?.steps[this.stepIndex] ?? null;
  }

  get pathRemaining(): Vec2[] {
    return this.path.slice(this.pathIndex);
  }

  say(text: string, seconds = 3.5): void {
    this.speech = { text, until: this.clock + seconds };
  }

  tick(dt: number, ctx: BrainContext): void {
    this.clock += dt;
    if (this.speech && this.speech.until < this.clock) this.speech = null;

    if (this.plan?.canceled?.()) this.abortPlan();

    if (this.interrupt) {
      this.interrupt.remaining -= dt;
      this.turnTowards(headingTo(this.pos, this.interrupt.face), dt);
      this.driver.anim = this.interrupt.remaining > 1.2 ? 'wave' : 'idle';
      this.driver.speed = 0;
      if (this.interrupt.remaining <= 0) this.interrupt = null;
      return;
    }

    switch (this.state) {
      case 'IDLE':
        this.idleAnim();
        this.timer -= dt;
        if (this.timer <= 0) {
          this.state = 'WAITING_TASK';
          this.timer = 0;
        }
        break;
      case 'WAITING_TASK':
        this.idleAnim();
        this.timer -= dt;
        if (this.timer <= 0) this.lookForWork(ctx);
        break;
      case 'RECEIVING_TASK':
        this.driver.anim = 'scan';
        this.driver.speed = 0;
        this.timer -= dt;
        if (this.timer <= 0) this.beginStep(0, ctx);
        break;
      case 'MOVING':
      case 'RETURNING':
        this.followPath(dt, ctx);
        break;
      case 'WORKING':
        this.work(dt, ctx);
        break;
      case 'RESTING':
        this.rest(dt, ctx);
        break;
      case 'ERROR':
        this.idleAnim();
        this.timer -= dt;
        if (this.timer <= 0) this.recoverFromError(ctx);
        break;
    }
  }

  /** Player talks to the NPC: it pauses, turns, waves and answers based on what it is doing. */
  talk(from: Vec2): string {
    const line = this.dialogueLine();
    if (this.state !== 'RESTING') this.interrupt = { remaining: 2.6, face: { ...from } };
    this.say(line, 4.5);
    return line;
  }

  // ------------------------------------------------------------------ state handlers

  private idleAnim(): void {
    this.driver.anim = 'idle';
    this.driver.speed = 0;
  }

  private lookForWork(ctx: BrainContext): void {
    if (ctx.workHeld) {
      this.timer = 0.5;
      return;
    }
    const tired = this.fatigue > 0 && ctx.random() < this.profile.restTendency * Math.min(1.5, this.fatigue / 2);
    const plan = (tired ? ctx.tasks.requestRest(this.profile) : null) ?? ctx.tasks.requestTask(this.profile, this.pos);
    if (plan) {
      this.startPlan(plan, ctx);
      return;
    }
    if (ctx.tasks.isPending?.(this.profile)) {
      this.timer = 0.25; // the WMS is assigning a task: ask again shortly, stay put
      return;
    }
    this.timer = 1.2 + ctx.random() * 1.5;
    if (dist(this.pos, this.profile.home) > 2.5) {
      this.startPlan({ id: `return-${this.profile.code}`, type: 'RETURN', title: '대기 위치로 복귀', steps: [{ kind: 'move', to: this.profile.home, label: '대기 위치로 이동' }] }, ctx);
    }
  }

  private startPlan(plan: TaskPlan, ctx: BrainContext): void {
    this.plan = plan;
    this.stepIndex = 0;
    this.errorRetries = 0;
    ctx.tasks.taskStarted?.(this.profile, plan);
    if (plan.type === 'RETURN' || plan.type === 'REST') {
      this.beginStep(0, ctx);
    } else {
      this.state = 'RECEIVING_TASK';
      this.timer = 0.9;
      this.stepDuration = 0.9;
    }
  }

  private beginStep(index: number, ctx: BrainContext): void {
    const plan = this.plan;
    if (!plan) {
      this.state = 'IDLE';
      return;
    }
    this.stepIndex = index;
    const step = plan.steps[index];
    if (!step) {
      this.completePlan(ctx);
      return;
    }
    switch (step.kind) {
      case 'move': {
        if (step.carry !== undefined) this.driver.carry = step.carry;
        const path = ctx.nav.findPath(this.pos, step.to);
        if (!path) {
          this.enterError('목적지까지 경로를 찾을 수 없어요');
          return;
        }
        this.path = path;
        this.pathIndex = 0;
        this.blockedTime = 0;
        this.saidExcuseMe = false;
        this.state = plan.type === 'RETURN' ? 'RETURNING' : 'MOVING';
        break;
      }
      case 'work': {
        let duration = step.duration / Math.max(0.2, this.profile.workSpeed);
        if (step.delayChance && ctx.random() < step.delayChance) {
          duration *= 2.2;
          this.say('어… 이거 한 번 더 확인할게요.', 3);
        }
        this.state = 'WORKING';
        this.timer = duration;
        this.stepDuration = duration;
        break;
      }
      case 'sit': {
        this.pos = { ...step.seat };
        this.heading = headingTo(step.seat, step.face);
        this.state = 'RESTING';
        this.timer = step.duration;
        this.stepDuration = step.duration;
        break;
      }
    }
  }

  private advance(ctx: BrainContext): void {
    this.beginStep(this.stepIndex + 1, ctx);
  }

  private completePlan(ctx: BrainContext): void {
    const plan = this.plan;
    this.plan = null;
    this.path = [];
    if (plan) {
      plan.release?.();
      ctx.tasks.taskCompleted?.(this.profile, plan);
      if (plan.type === 'REST') this.fatigue = 0;
      else if (plan.type !== 'RETURN') {
        this.completed += 1;
        this.fatigue += 1;
      }
    }
    this.driver.carry = null;
    this.state = 'IDLE';
    this.timer = 0.6 + ctx.random() * 0.8;
  }

  private abortPlan(): void {
    this.plan?.release?.();
    this.plan = null;
    this.path = [];
    this.driver.carry = null;
    this.state = 'IDLE';
    this.timer = 2;
  }

  private enterError(reason: string): void {
    this.errorRetries += 1;
    this.state = 'ERROR';
    this.timer = 2;
    this.stepDuration = 2;
    this.say(`⚠ ${reason}`, 2.5);
  }

  private recoverFromError(ctx: BrainContext): void {
    if (!this.plan || this.errorRetries > 3) {
      this.abortPlan();
      return;
    }
    this.beginStep(this.stepIndex, ctx);
  }

  private work(dt: number, ctx: BrainContext): void {
    const step = this.currentStep;
    if (!step || step.kind !== 'work') {
      this.advance(ctx);
      return;
    }
    this.driver.anim = step.anim;
    this.driver.speed = 0;
    if (step.face) this.turnTowards(headingTo(this.pos, step.face), dt);
    this.timer -= dt;
    if (this.timer <= 0) {
      if (step.command) ctx.tasks.report(step.command, this.profile);
      if (step.carry !== undefined) this.driver.carry = step.carry;
      this.advance(ctx);
    }
  }

  private rest(dt: number, ctx: BrainContext): void {
    const step = this.currentStep;
    this.driver.anim = 'sit';
    this.driver.speed = 0;
    this.timer -= dt;
    if (this.timer <= 0) {
      if (step && step.kind === 'sit') this.pos = { ...step.approach };
      this.advance(ctx);
    }
  }

  private followPath(dt: number, ctx: BrainContext): void {
    const target = this.path[this.pathIndex];
    if (!target) {
      this.advance(ctx);
      return;
    }
    const dx = target.x - this.pos.x;
    const dz = target.z - this.pos.z;
    const d = Math.hypot(dx, dz);
    const carry = this.driver.carry;
    this.driver.anim = locomotionAnim(carry, true);
    const base = NPC_WALK_SPEED * this.profile.movementSpeed * (carry ? 0.85 : 1) * (carry === 'cart' ? 0.85 : 1);
    const maxStep = base * dt;

    if (d <= Math.max(0.05, maxStep)) {
      this.pos = { x: target.x, z: target.z };
      this.pathIndex += 1;
      this.driver.speed = base;
      if (this.pathIndex >= this.path.length) this.advance(ctx);
      return;
    }

    const dirX = dx / d;
    const dirZ = dz / d;
    let speedScale = 1;
    let lateral = 0;
    let blockedByPlayer = false;
    // The player is never walked through.
    const agents = this.clock < this.squeezeUntil ? ctx.agents.filter((a) => a.id === 'player') : ctx.agents;

    for (const a of agents) {
      if (a.id === this.profile.code) continue;
      const ox = a.x - this.pos.x;
      const oz = a.z - this.pos.z;
      const od = Math.hypot(ox, oz);
      if (od > 2.6) continue;
      const ahead = ox * dirX + oz * dirZ;
      if (ahead <= 0) continue;
      const side = ox * -dirZ + oz * dirX;
      const minSep = a.radius + NPC_RADIUS + 0.2;
      if (Math.abs(side) > minSep + 0.25 || ahead > 2.2) continue;
      if (a.priority < this.priority) {
        // They have right of way: slow down, then wait.
        speedScale = Math.min(speedScale, ahead < minSep + 0.35 ? 0 : (ahead - minSep) / 1.4);
        if (a.id === 'player') blockedByPlayer = true;
      } else {
        lateral += side >= 0 ? -1 : 1;
        if (ahead < minSep + 0.15) speedScale = Math.min(speedScale, 0.35);
      }
    }

    const stepLen = maxStep * speedScale;
    let nx = this.pos.x + dirX * stepLen;
    let nz = this.pos.z + dirZ * stepLen;
    if (lateral !== 0) {
      const lx = nx + -dirZ * Math.sign(lateral) * 0.7 * dt;
      const lz = nz + dirX * Math.sign(lateral) * 0.7 * dt;
      if (ctx.nav.isWalkable({ x: lx, z: lz })) {
        nx = lx;
        nz = lz;
      }
    }

    // Stay on the navigation grid. Avoidance can push the NPC off its planned line; then the straight
    // line to the waypoint is no longer guaranteed clear, so stop and re-plan from here.
    if (ctx.nav.isWalkable(this.pos) && !ctx.nav.isWalkable({ x: nx, z: nz })) {
      nx = this.pos.x;
      nz = this.pos.z;
      if (this.clock - this.lastReplan > 0.5) {
        this.lastReplan = this.clock;
        const goal = this.path[this.path.length - 1];
        const path = ctx.nav.findPath(this.pos, goal);
        if (path) {
          this.path = path;
          this.pathIndex = 0;
        }
      }
    }

    // Hard constraint: never walk into another body (kinematic capsules do not push each other).
    for (const a of agents) {
      if (a.id === this.profile.code) continue;
      const before = Math.hypot(a.x - this.pos.x, a.z - this.pos.z);
      const after = Math.hypot(a.x - nx, a.z - nz);
      if (after < a.radius + NPC_RADIUS + 0.06 && after < before) {
        nx = this.pos.x;
        nz = this.pos.z;
        break;
      }
    }

    const mx = nx - this.pos.x;
    const mz = nz - this.pos.z;
    const moved = Math.hypot(mx, mz);
    this.pos = { x: nx, z: nz };
    this.driver.speed = moved / Math.max(dt, 1e-4);
    this.turnTowards(moved > 1e-4 ? Math.atan2(mx, mz) : Math.atan2(dirX, dirZ), dt);

    // Blocked = no real progress towards the waypoint (sideways avoidance alone does not count).
    const progress = d - Math.hypot(target.x - nx, target.z - nz);
    if (progress < maxStep * 0.15) {
      this.blockedTime += dt;
      // Someone is standing on (or crowding) the destination: close enough is good enough.
      const lastWaypoint = this.pathIndex === this.path.length - 1;
      if (lastWaypoint && this.blockedTime > 1.5 && d < ARRIVE_CROWDED && ctx.nav.isWalkable(this.pos)) {
        this.pathIndex = this.path.length;
        this.blockedTime = 0;
        this.advance(ctx);
        return;
      }
      if (blockedByPlayer && this.blockedTime > 1.2 && !this.saidExcuseMe) {
        this.say('잠시만요, 지나갈게요!', 2.5);
        this.saidExcuseMe = true;
      }
      if (this.blockedTime > SQUEEZE_AFTER && this.blockedTime - dt <= SQUEEZE_AFTER) this.squeezeUntil = this.clock + SQUEEZE_SECONDS;
      if (this.blockedTime > 4 && this.blockedTime - dt <= 4) this.sidestep(dirX, dirZ, ctx);
      if (this.blockedTime > 10) this.enterError('통로가 막혀 있어요');
    } else {
      this.blockedTime = Math.max(0, this.blockedTime - dt * 2);
      if (this.blockedTime === 0) this.saidExcuseMe = false;
    }
  }

  /** Inserts a short detour waypoint to the side when stuck behind someone for a while. */
  private sidestep(dirX: number, dirZ: number, ctx: BrainContext): void {
    for (const sign of [1, -1]) {
      const p = { x: this.pos.x + -dirZ * sign * 1.1, z: this.pos.z + dirX * sign * 1.1 };
      if (ctx.nav.isWalkable(p) && ctx.nav.lineOfSight(this.pos, p)) {
        this.path.splice(this.pathIndex, 0, p);
        return;
      }
    }
  }

  private turnTowards(target: number, dt: number): void {
    let diff = target - this.heading;
    diff = Math.atan2(Math.sin(diff), Math.cos(diff));
    this.heading += diff * Math.min(1, dt * 9);
  }

  private dialogueLine(): string {
    const job = JOB_META[this.profile.job].name;
    const step = this.currentStep;
    const title = this.plan?.title;
    switch (this.state) {
      case 'MOVING':
        return `${title ?? '작업'} 중이에요. 지금은 '${step?.label ?? '이동'}' 하는 중!`;
      case 'WORKING':
        return `${step?.label ?? '작업'} 중이에요. 금방 끝나요!`;
      case 'RECEIVING_TASK':
        return `방금 PDA로 새 작업을 받았어요: ${title ?? ''}`;
      case 'RETURNING':
        return '작업 끝내고 대기 위치로 돌아가는 중이에요.';
      case 'RESTING':
        return '잠깐 쉬는 중이에요 ☕ 금방 돌아갈게요!';
      case 'ERROR':
        return '통로가 막혀서 길을 다시 찾고 있어요.';
      default:
        return `안녕하세요! ${job} 담당 ${this.profile.name}입니다. 오늘 ${this.completed}건 처리했어요.`;
    }
  }
}
