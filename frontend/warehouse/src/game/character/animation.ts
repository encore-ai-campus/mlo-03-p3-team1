/** Animation clips of the procedural low-poly characters (PRD §4.1 required animations). */
export type AnimName =
  | 'idle'
  | 'walk'
  | 'run'
  | 'jump'
  | 'pick'
  | 'carry'
  | 'scan'
  | 'inspect'
  | 'pack'
  | 'pushCart'
  | 'sit'
  | 'wave';

export type CarryKind = 'box' | 'tote' | 'parcel' | 'cart' | null;

/**
 * Mutable animation input read every frame by CharacterModel. Game logic writes it, the renderer
 * reads it — no React re-render per frame.
 */
export interface AnimDriver {
  anim: AnimName;
  carry: CarryKind;
  /** Actual horizontal speed in m/s (drives leg cadence). */
  speed: number;
  /** Sideways tilt of the carried load, −1 (about to fall left) … +1 (right). */
  tilt: number;
  /** Parcels stacked in the arms (carry 'parcel'). */
  stack: number;
}

export const createAnimDriver = (): AnimDriver => ({ anim: 'idle', carry: null, speed: 0, tilt: 0, stack: 1 });

/** Clip for walking or standing with (or without) something in the hands. */
export function locomotionAnim(carry: CarryKind, moving: boolean, running = false): AnimName {
  if (carry === 'cart') return 'pushCart';
  if (carry) return 'carry';
  if (!moving) return 'idle';
  return running ? 'run' : 'walk';
}
