/**
 * The player's score: every finished unit of work is graded from its mini-games, how steadily heavy
 * loads were carried, how fast it was done and the mistakes made on the way. Clean jobs in a row build
 * a combo multiplier. No rendering dependency (unit-tested); scoreKeeper.ts wires it to the HUD.
 */
import type { PlayerJobType } from '../work/PlayerWork';
import type { MiniGameResult } from '../minigames/types';

export type MistakeCode = 'WRONG_LOCATION' | 'WRONG_DOCK' | 'WRONG_STATION' | 'NOT_INSPECTED' | 'DROP';

export const MISTAKES: Record<MistakeCode, { label: string; penalty: number }> = {
  WRONG_LOCATION: { label: '로케이션 불일치', penalty: 30 },
  WRONG_DOCK: { label: '도크 불일치', penalty: 30 },
  WRONG_STATION: { label: '다른 포장대', penalty: 20 },
  NOT_INSPECTED: { label: '검수 전 투입 시도', penalty: 15 },
  DROP: { label: '짐 떨어뜨림', penalty: 50 },
};

export type JobGrade = 'S' | 'A' | 'B' | 'C' | 'D';

/** Size of a unit of work: pick lines of an order, parcels carried in one trip. */
export interface JobSize {
  lines?: number;
  parcels?: number;
}

export interface JobScore {
  id: number;
  type: PlayerJobType;
  title: string;
  base: number;
  /** Mini-game points (0–100 each). */
  skill: number;
  skillMax: number;
  /** Steadiness of heavy carries (0–100), null when nothing heavy was carried. */
  balance: number | null;
  speed: number;
  penalty: number;
  /** Combo multiplier applied to this job (1.0 = none). */
  multiplier: number;
  total: number;
  grade: JobGrade;
  seconds: number;
  games: MiniGameResult[];
  mistakes: MistakeCode[];
}

const JOB_TYPES: PlayerJobType[] = ['INBOUND_RECEIVE', 'PUTAWAY', 'PICKING', 'PACKING', 'SHIPPING'];
const GRADES: JobGrade[] = ['S', 'A', 'B', 'C', 'D'];

export const SPEED_BONUS = 60;
export const CANCEL_PENALTY = 20;
const MIN_BALANCE_SECONDS = 1.5;

export function jobBase(type: PlayerJobType, size: JobSize): number {
  switch (type) {
    case 'INBOUND_RECEIVE':
    case 'PUTAWAY':
      return 100;
    case 'PICKING':
      return 80 + 30 * (size.lines ?? 1);
    case 'PACKING':
      return 120;
    case 'SHIPPING': {
      const n = size.parcels ?? 1;
      return 80 * n + 40 * (n - 1);
    }
  }
}

/** Seconds a unit of work is expected to take (full speed bonus at or under it, none at twice). */
export function jobPar(type: PlayerJobType, size: JobSize): number {
  switch (type) {
    case 'INBOUND_RECEIVE':
      return 40;
    case 'PUTAWAY':
      return 35;
    case 'PICKING':
      return 20 + 10 * (size.lines ?? 1);
    case 'PACKING':
      return 30;
    case 'SHIPPING':
      return 20 + 8 * (size.parcels ?? 1);
  }
}

export function gradeFor(ratio: number): JobGrade {
  if (ratio >= 0.9) return 'S';
  if (ratio >= 0.75) return 'A';
  if (ratio >= 0.55) return 'B';
  if (ratio >= 0.35) return 'C';
  return 'D';
}

export const comboMultiplier = (combo: number) => 1 + 0.1 * Math.min(combo, 10);

interface OpenJob {
  type: PlayerJobType;
  startedAt: number;
  games: MiniGameResult[];
  mistakes: MistakeCode[];
  carried: number;
  steady: number;
}

export interface TypeStats {
  count: number;
  points: number;
  best: JobGrade | null;
}

export class ScoreBook {
  total = 0;
  /** Clean jobs in a row. */
  combo = 0;
  history: JobScore[] = [];
  private job: OpenJob | null = null;
  /** Results of a mini-game played before its job existed (the dock scan comes before the claim). */
  private pending: MiniGameResult[] = [];
  private seq = 0;
  private readonly byType = Object.fromEntries(JOB_TYPES.map((t) => [t, { count: 0, points: 0, best: null }])) as Record<PlayerJobType, TypeStats>;

  get active(): PlayerJobType | null {
    return this.job?.type ?? null;
  }

  startJob(type: PlayerJobType, at: number): void {
    this.job = { type, startedAt: at, games: this.pending, mistakes: [], carried: 0, steady: 0 };
    this.pending = [];
  }

  addGame(result: MiniGameResult): void {
    (this.job ? this.job.games : this.pending).push(result);
  }

  /** Mistakes count against the open job; without one (e.g. a wrong dock with nothing in hand) they are ignored. */
  addMistake(code: MistakeCode): boolean {
    if (!this.job) return false;
    this.job.mistakes.push(code);
    return true;
  }

  /** Time spent carrying a heavy load, and how much of it was steady. */
  addCarry(seconds: number, steady: boolean): void {
    if (!this.job) return;
    this.job.carried += seconds;
    if (steady) this.job.steady += seconds;
  }

  /** Mini-game results waiting for a job that never started (the claim was refused). */
  discardPending(): void {
    this.pending = [];
  }

  finishJob(type: PlayerJobType, at: number, size: JobSize, title: string): JobScore {
    const job = this.job?.type === type ? this.job : { type, startedAt: at, games: this.pending, mistakes: [], carried: 0, steady: 0 };
    this.job = null;
    this.pending = [];
    const seconds = Math.max(0, at - job.startedAt);
    const base = jobBase(type, size);
    const skill = job.games.reduce((s, g) => s + g.points, 0);
    const skillMax = 100 * job.games.length;
    const balance = job.carried >= MIN_BALANCE_SECONDS ? Math.round((100 * job.steady) / job.carried) : null;
    const par = jobPar(type, size);
    const speed = Math.round(SPEED_BONUS * Math.max(0, Math.min(1, (2 * par - seconds) / par)));
    const penalty = job.mistakes.reduce((s, m) => s + MISTAKES[m].penalty, 0);
    const raw = base + skill + (balance ?? 0) + speed - penalty;
    const max = base + skillMax + (balance === null ? 0 : 100) + SPEED_BONUS;
    const grade = gradeFor(raw / max);
    const clean = job.mistakes.length === 0 && (grade === 'S' || grade === 'A' || grade === 'B');
    this.combo = clean ? this.combo + 1 : 0;
    const multiplier = comboMultiplier(this.combo);
    const total = Math.round(Math.max(0, raw) * multiplier);
    this.total += total;
    const score: JobScore = { id: ++this.seq, type, title, base, skill, skillMax, balance, speed, penalty, multiplier, total, grade, seconds: Math.round(seconds), games: job.games, mistakes: job.mistakes };
    this.history = [score, ...this.history].slice(0, 50);
    const stats = this.byType[type];
    stats.count += 1;
    stats.points += total;
    if (stats.best === null || GRADES.indexOf(grade) < GRADES.indexOf(stats.best)) stats.best = grade;
    return score;
  }

  /** The player gave the work back: combo lost and a small penalty. Returns the points taken. */
  cancelJob(): number {
    if (!this.job) return 0;
    this.job = null;
    this.pending = [];
    this.combo = 0;
    const taken = Math.min(this.total, CANCEL_PENALTY);
    this.total -= taken;
    return taken;
  }

  /** The WMS took the work away (restart, closed task): no penalty, nothing scored. */
  dropJob(): void {
    this.job = null;
    this.pending = [];
  }

  /** Jobs, points and best grade per kind of work (whole session). */
  stats(): Record<PlayerJobType, TypeStats> {
    return Object.fromEntries(JOB_TYPES.map((t) => [t, { ...this.byType[t] }])) as Record<PlayerJobType, TypeStats>;
  }
}
