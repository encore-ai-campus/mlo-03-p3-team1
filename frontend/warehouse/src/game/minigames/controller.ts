/**
 * The mini-game being played (one at a time). The interaction system opens it and waits for the
 * result; the overlay renders the spec from the store and reports back here.
 */
import { useGameStore } from '../../state/gameStore';
import { makeResult, type MiniGameResult, type MiniGameSpec } from './types';

class MiniGameController {
  private resolve: ((result: MiniGameResult | null) => void) | null = null;
  /**
   * Set by the game on screen: where an automated player (E2E, real mouse / keyboard input) should aim
   * or whether now is the moment to press. Shape depends on the game.
   */
  probe: (() => unknown) | null = null;
  /** Results played this session, latest last (debug / E2E). */
  readonly results: MiniGameResult[] = [];

  get active(): boolean {
    return this.resolve !== null;
  }

  /** Shows the game; resolves with its result, or null when the player stops it (Esc). */
  open(spec: MiniGameSpec): Promise<MiniGameResult | null> {
    this.cancel();
    useGameStore.getState().setMiniGame(spec);
    return new Promise((resolve) => {
      this.resolve = resolve;
    });
  }

  finish(result: MiniGameResult): void {
    const resolve = this.resolve;
    if (resolve) this.results.push(result);
    if (this.results.length > 100) this.results.shift();
    this.close();
    resolve?.(result);
  }

  cancel(): void {
    const resolve = this.resolve;
    this.close();
    resolve?.(null);
  }

  /** Debug / tests: ends the current game with this accuracy without playing it. */
  solve(accuracy = 1): boolean {
    const spec = useGameStore.getState().minigame;
    if (!spec || !this.resolve) return false;
    this.finish(makeResult(spec.kind, accuracy, 0, 1, 'auto'));
    return true;
  }

  private close(): void {
    this.resolve = null;
    this.probe = null;
    if (useGameStore.getState().minigame) useGameStore.getState().setMiniGame(null);
  }
}

export const miniGames = new MiniGameController();
