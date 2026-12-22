/**
 * Carrying a heavy load (or a stack of parcels) is a balance game: the load tips over like an
 * inverted pendulum. Walking, running and sharp turns push it; Q / R push it back. Standing still the
 * worker steadies it, so the challenge is to keep it level while moving.
 */
import { clamp01 } from './rng';

export const BALANCE = {
  /** Loads below this difficulty are carried without the gauge. */
  minDifficulty: 0.2,
  /** |tilt| below this counts as "steady" for the score. */
  steady: 0.35,
  /** Player run speed (m/s): movement is measured against it. */
  runSpeed: 7.4,
  maxStack: 4,
};

/** 0 = trivial … 1 = one heavy carton; every extra parcel on the stack adds 0.35. */
export function loadDifficulty(weightKg: number, count: number): number {
  return Math.min(2, clamp01((weightKg - 3) / 9) + 0.35 * Math.max(0, count - 1));
}

export interface BalanceState {
  /** −1 (falls left) … +1 (falls right). */
  tilt: number;
  vel: number;
}

export interface BalanceInput {
  /** −1 = Q (push left), +1 = R (push right). */
  lean: number;
  /** Horizontal speed, m/s. */
  speed: number;
  running: boolean;
  /** Heading change, rad/s (positive = turning left). A turn throws the load outwards. */
  turnRate: number;
}

/**
 * Advances the load by dt seconds. Returns true when it falls.
 *
 * Moving, the load tips over (the further it leans, the faster) and every step shakes it; stopped,
 * the worker steadies it and it comes back to level within a couple of seconds. Pushing on it for too
 * long (Q / R held) still tips it over.
 */
export function stepBalance(s: BalanceState, input: BalanceInput, difficulty: number, dt: number, gauss: () => number): boolean {
  const move = clamp01(input.speed / BALANCE.runSpeed);
  // 1 when (nearly) stopped: both hands steady the load.
  const still = clamp01(1 - input.speed / 0.8);
  const instability = (0.55 + 1.25 * difficulty) * move - 3 * still;
  const damping = 1.7 + 2 * still;
  const noise = (0.15 + 0.85 * difficulty) * (0.1 + 0.9 * move) * (input.running ? 1.5 : 1);
  const turn = 0.55 * (0.6 + difficulty) * Math.max(-4, Math.min(4, input.turnRate)) * move;
  s.vel += (instability * s.tilt - damping * s.vel + 3.4 * input.lean + turn) * dt + noise * Math.sqrt(dt) * gauss();
  s.tilt += s.vel * dt;
  return Math.abs(s.tilt) >= 1;
}
