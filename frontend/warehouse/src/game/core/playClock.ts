/**
 * Time the player can act. It stands still while the center is locked (SessionLock), so nothing the
 * player does runs out or finishes meanwhile. Trucks and colleagues go on: they follow the real time.
 */
export class PlayClock {
  private lockedAt: number | null = null;
  private lost = 0;

  constructor(private readonly clock: () => number = () => Date.now() / 1000) {}

  get paused(): boolean {
    return this.lockedAt !== null;
  }

  pause(): void {
    this.lockedAt ??= this.clock();
  }

  resume(): void {
    if (this.lockedAt !== null) this.lost += this.clock() - this.lockedAt;
    this.lockedAt = null;
  }

  /** Seconds, only good for differences. */
  now = (): number => (this.lockedAt ?? this.clock()) - this.lost;
}

export const playClock = new PlayClock();
