/**
 * Wires the score book to the game: work events (PlayerWork), mini-game results, heavy carries and
 * drops come in; the HUD gets the totals and a result card per finished job. The best total is kept in
 * localStorage (the session total starts at 0 on every load, like the local simulation).
 */
import { playClock } from '../core/playClock';
import { useGameStore } from '../../state/gameStore';
import type { MiniGameResult } from '../minigames/types';
import { PLAYER_JOB_LABEL, type WorkEvent } from '../work/PlayerWork';
import { MISTAKES, ScoreBook, type MistakeCode } from './ScoreBook';

const BEST_KEY = 'vw.score.best';

function readBest(): number {
  try {
    return Number(globalThis.localStorage?.getItem(BEST_KEY)) || 0;
  } catch {
    return 0;
  }
}

function writeBest(value: number): void {
  try {
    globalThis.localStorage?.setItem(BEST_KEY, String(value));
  } catch {
    /* private mode */
  }
}

export class ScoreKeeper {
  readonly book = new ScoreBook();
  private best = readBest();

  constructor(private readonly now: () => number = playClock.now) {
    this.publish();
  }

  onWork = (event: WorkEvent): void => {
    const store = useGameStore.getState();
    switch (event.type) {
      case 'started':
        this.book.startJob(event.job, this.now());
        break;
      case 'finished': {
        const score = this.book.finishJob(event.job, this.now(), event.size, event.title);
        if (this.book.total > this.best) {
          this.best = this.book.total;
          writeBest(this.best);
        }
        store.showJobResult(score);
        store.log(`[점수] ${PLAYER_JOB_LABEL[event.job]} ${score.grade}등급 +${score.total}점 (누적 ${this.book.total.toLocaleString()}점)`);
        break;
      }
      case 'cancelled': {
        const taken = this.book.cancelJob();
        store.toast(`작업 취소 · 콤보가 초기화됐어요${taken ? ` (−${taken}점)` : ''}`, 'warn');
        break;
      }
      case 'lost':
        this.book.dropJob();
        break;
      case 'mistake':
        this.mistake(event.code);
        break;
    }
    this.publish();
  };

  addGame(result: MiniGameResult): void {
    this.book.addGame(result);
    this.publish();
  }

  addCarry(seconds: number, steady: boolean): void {
    this.book.addCarry(seconds, steady);
  }

  /** The heavy load fell. Returns the penalty (0 outside a job). */
  drop(): number {
    return this.mistake('DROP');
  }

  /** After a work action: results of a mini-game whose job never started are dropped. */
  settle(): void {
    if (!this.book.active) this.book.discardPending();
  }

  private mistake(code: MistakeCode): number {
    if (!this.book.addMistake(code)) return 0;
    this.book.combo = 0;
    useGameStore.getState().toast(`감점 −${MISTAKES[code].penalty} · ${MISTAKES[code].label} (콤보 초기화)`, 'warn');
    return MISTAKES[code].penalty;
  }

  private publish(): void {
    const b = this.book;
    useGameStore.getState().setScore({ total: b.total, combo: b.combo, best: Math.max(this.best, b.total), history: b.history.slice(0, 20), stats: b.stats() });
  }
}
