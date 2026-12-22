import { create } from 'zustand';
import type { ZoneId } from '../domain/types';
import type { MiniGameSpec } from '../game/minigames/types';
import type { NpcSnapshot } from '../game/npc/types';
import type { JobScore, TypeStats } from '../game/score/ScoreBook';
import type { PlayerJobType } from '../game/work/PlayerWork';
import type { WorkView } from '../game/work/PlayerWork';
import type { Rect } from '../game/world/geometry';
import type { InteractableKind } from '../game/world/layout';

export type Phase = 'loading' | 'ready' | 'playing';
export type PdaTab = 'transfer' | 'stock' | 'movements' | 'home' | 'tasks' | 'inbound' | 'putaway' | 'inventory' | 'picking' | 'inspection' | 'packing' | 'shipping' | 'history';
export type ToastTone = 'info' | 'success' | 'warn';

export interface Toast {
  id: number;
  text: string;
  tone: ToastTone;
}

export interface InteractionTarget {
  id: string;
  kind: InteractableKind;
  label: string;
  anchor: { x: number; y: number; z: number };
  npcCode?: string;
  locations?: string[];
  entityId?: string;
  /** Footprint of the object (the player turns towards it while working). */
  rect?: Rect;
}

export interface OnboardingTask {
  id: string;
  title: string;
  done: boolean;
  xp: number;
}

export interface ScoreState {
  total: number;
  combo: number;
  /** Best session total on this browser. */
  best: number;
  /** Latest jobs first. */
  history: JobScore[];
  stats: Record<PlayerJobType, TypeStats> | null;
}

/** Heavy load in the arms: the balance gauge. */
export interface BalanceView {
  label: string;
  weightKg: number;
  count: number;
}

export interface HistoryEntry {
  at: string;
  text: string;
}

const ONBOARDING: Omit<OnboardingTask, 'done'>[] = [
  { id: 'checkin', title: '출근 체크하기 (직원 출입구)', xp: 100 },
  { id: 'visit-RECEIVING', title: '입고 구역 둘러보기', xp: 100 },
  { id: 'visit-INSPECTION', title: '검수 구역 둘러보기', xp: 100 },
  { id: 'visit-STORAGE', title: '보관 구역 둘러보기', xp: 100 },
  { id: 'visit-PICKING', title: '피킹 구역 둘러보기', xp: 100 },
  { id: 'visit-PACKING', title: '포장 구역 둘러보기', xp: 100 },
  { id: 'visit-SHIPPING', title: '출고 구역 둘러보기', xp: 100 },
  { id: 'pda', title: 'PDA 열어보기 (F)', xp: 100 },
  { id: 'rack', title: '랙 로케이션 조회하기 (E)', xp: 100 },
  { id: 'talk', title: '동료 NPC에게 말 걸기 (E)', xp: 100 },
  { id: 'job-INBOUND_RECEIVE', title: '입고 검수 1건 처리 (입고 도크 팔레트)', xp: 100 },
  { id: 'job-PUTAWAY', title: '적치 1건 처리 (적치 대기 팔레트)', xp: 100 },
  { id: 'job-PICKING', title: '주문 피킹 1건 처리 (피킹 카트)', xp: 100 },
  { id: 'job-PACKING', title: '포장 1건 처리 (PACK-IN 토트)', xp: 100 },
  { id: 'job-SHIPPING', title: '출고 1건 처리 (분류 라인 끝)', xp: 100 },
];

const XP_PER_LEVEL = 1000;
const TITLES = ['신입 물류 직원', '물류 직원', '선임 물류 직원', '물류 리더'];

interface GameState {
  phase: Phase;
  /** Why the game cannot start (shown on the start screen). */
  blocked: string | null;
  pdaOpen: boolean;
  pdaTab: PdaTab;
  pdaLocations: string[] | null;
  statusOpen: boolean;
  minimapOpen: boolean;
  target: InteractionTarget | null;
  zone: ZoneId | null;
  toasts: Toast[];
  history: HistoryEntry[];
  worker: { id: string; title: string; level: number; xp: number; checkedIn: boolean };
  tasks: OnboardingTask[];
  npcs: NpcSnapshot[];
  /** The player's current warehouse work (null = hands free). */
  work: WorkView | null;
  /** Units of work the player finished this session. */
  workDone: number;
  /** Timed action in progress (progress itself is read from playerRuntime.action). */
  action: { label: string; duration: number } | null;
  /** Mini-game on screen. */
  minigame: MiniGameSpec | null;
  score: ScoreState;
  /** Result card of the last finished job (shown for a few seconds). */
  jobResult: JobScore | null;
  balance: BalanceView | null;

  setPhase(phase: Phase): void;
  block(reason: string): void;
  openPda(tab?: PdaTab, locations?: string[] | null): void;
  closePda(): void;
  togglePda(): void;
  setPdaTab(tab: PdaTab): void;
  toggleStatus(): void;
  setStatusOpen(open: boolean): void;
  toggleMinimap(): void;
  setTarget(target: InteractionTarget | null): void;
  setZone(zone: ZoneId | null): void;
  toast(text: string, tone?: ToastTone): void;
  dismissToast(id: number): void;
  log(text: string): void;
  checkIn(): boolean;
  completeTask(id: string): void;
  gainXp(amount: number): void;
  setNpcs(npcs: NpcSnapshot[]): void;
  setWork(work: WorkView | null, done?: number): void;
  setAction(action: { label: string; duration: number } | null): void;
  setMiniGame(spec: MiniGameSpec | null): void;
  setScore(score: ScoreState): void;
  showJobResult(score: JobScore | null): void;
  setBalance(balance: BalanceView | null): void;
}

let toastSeq = 0;
let resultTimer: ReturnType<typeof setTimeout> | undefined;
const JOB_RESULT_MS = 5200;
const timeLabel = () => new Date().toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit', second: '2-digit' });

export const useGameStore = create<GameState>()((set, get) => ({
  phase: 'loading',
  blocked: null,
  pdaOpen: false,
  pdaTab: 'home',
  pdaLocations: null,
  statusOpen: false,
  minimapOpen: true,
  target: null,
  zone: null,
  toasts: [],
  history: [],
  worker: { id: 'WORKER-001', title: TITLES[0], level: 1, xp: 0, checkedIn: false },
  tasks: ONBOARDING.map((t) => ({ ...t, done: false })),
  npcs: [],
  work: null,
  workDone: 0,
  action: null,
  minigame: null,
  score: { total: 0, combo: 0, best: 0, history: [], stats: null },
  jobResult: null,
  balance: null,

  setPhase: (phase) => set({ phase }),
  block: (blocked) => set({ blocked }),
  openPda: (tab = 'home', locations = null) => {
    set({ pdaOpen: true, pdaTab: tab, pdaLocations: locations ?? get().pdaLocations, statusOpen: false });
    get().completeTask('pda');
  },
  closePda: () => set({ pdaOpen: false }),
  togglePda: () => (get().pdaOpen ? get().closePda() : get().openPda(get().pdaTab)),
  setPdaTab: (pdaTab) => set({ pdaTab }),
  toggleStatus: () => set((s) => ({ statusOpen: !s.statusOpen, pdaOpen: s.statusOpen ? s.pdaOpen : false })),
  setStatusOpen: (statusOpen) => set({ statusOpen }),
  toggleMinimap: () => set((s) => ({ minimapOpen: !s.minimapOpen })),
  setTarget: (target) => {
    const current = get().target;
    if (current?.id === target?.id && current?.label === target?.label) return;
    set({ target });
  },
  setZone: (zone) => {
    if (get().zone === zone) return;
    set({ zone });
    if (zone) get().completeTask(`visit-${zone}`);
  },
  toast: (text, tone = 'info') => {
    const id = ++toastSeq;
    set((s) => ({ toasts: [...s.toasts.slice(-3), { id, text, tone }] }));
    setTimeout(() => get().dismissToast(id), 4200);
  },
  dismissToast: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
  log: (text) => set((s) => ({ history: [{ at: timeLabel(), text }, ...s.history].slice(0, 60) })),
  checkIn: () => {
    if (get().worker.checkedIn) return false;
    set((s) => ({ worker: { ...s.worker, checkedIn: true } }));
    get().completeTask('checkin');
    return true;
  },
  completeTask: (id) => {
    const task = get().tasks.find((t) => t.id === id);
    if (!task || task.done) return;
    set((s) => ({ tasks: s.tasks.map((t) => (t.id === id ? { ...t, done: true } : t)) }));
    get().toast(`오늘의 작업 완료 · ${task.title} (+${task.xp} XP)`, 'success');
    get().log(`[교육] ${task.title} 완료`);
    get().gainXp(task.xp);
  },
  gainXp: (amount) => {
    const before = get().worker.level;
    set((s) => {
      let xp = s.worker.xp + amount;
      let level = s.worker.level;
      while (xp >= XP_PER_LEVEL) {
        xp -= XP_PER_LEVEL;
        level += 1;
      }
      return { worker: { ...s.worker, xp, level, title: TITLES[Math.min(level - 1, TITLES.length - 1)] } };
    });
    const { level, title } = get().worker;
    if (level > before) get().toast(`레벨 업! LEVEL ${String(level).padStart(2, '0')} · ${title}`, 'success');
  },
  setNpcs: (npcs) => set({ npcs }),
  setWork: (work, done) => set((s) => ({ work, workDone: done ?? s.workDone })),
  setAction: (action) => set({ action }),
  setMiniGame: (minigame) => set({ minigame }),
  setScore: (score) => set({ score }),
  showJobResult: (jobResult) => {
    clearTimeout(resultTimer);
    set({ jobResult });
    if (jobResult) resultTimer = setTimeout(() => set((s) => (s.jobResult?.id === jobResult.id ? { jobResult: null } : {})), JOB_RESULT_MS);
  },
  setBalance: (balance) => {
    const cur = get().balance;
    if (cur === balance || (cur && balance && cur.label === balance.label && cur.count === balance.count && cur.weightKg === balance.weightKg)) return;
    set({ balance });
  },
}));

export const XP_TO_LEVEL = XP_PER_LEVEL;
