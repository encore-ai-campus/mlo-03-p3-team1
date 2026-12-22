import { createAnimDriver, type AnimName } from '../character/animation';
import type { Vec2 } from '../world/geometry';
import { PLAYER_SPAWN } from '../world/layout';

/** A timed work action: the player stands still facing `face` and plays `anim` until it finishes. */
export interface PlayerAction {
  label: string;
  anim: AnimName;
  duration: number;
  elapsed: number;
  face: Vec2 | null;
  /** Applies the action; a Promise when the WMS server has to answer first (API mode). */
  finish: () => void | Promise<void>;
  /** Animation done, waiting for the WMS answer: the player keeps standing still. */
  waiting?: boolean;
  /** A mini-game is being played: the timer waits for its result. */
  held?: boolean;
}

/**
 * Per-frame mutable state shared by the player controller, camera, interaction system, NPCs and the
 * minimap. Kept outside React/Zustand on purpose: it changes every frame.
 */
export const playerRuntime = {
  id: 'WORKER-001',
  x: PLAYER_SPAWN.x,
  y: 0,
  z: PLAYER_SPAWN.z,
  heading: PLAYER_SPAWN.rotationY,
  grounded: true,
  driver: createAnimDriver(),
  /** Set to teleport the player on the next frame (debug / respawn). */
  teleport: null as { x: number; z: number } | null,
  action: null as PlayerAction | null,
};

export const cameraRuntime = {
  yaw: 0,
  pitch: 0.38,
  distance: 6.5,
  /** Seconds since the last mouse look input (drives camera auto-follow). */
  idleLook: 0,
};

/** Balance of the heavy load in the player's arms (BalanceSystem writes, the gauge reads). */
export const balanceRuntime = {
  tilt: 0,
  vel: 0,
  difficulty: 0,
  /** Seconds left of the "load dropped" flash. */
  dropped: 0,
};
