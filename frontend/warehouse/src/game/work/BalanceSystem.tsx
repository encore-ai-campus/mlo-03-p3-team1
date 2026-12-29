import { useFrame } from '@react-three/fiber';
import { useRef } from 'react';
import { config } from '../../config';
import { useGameStore } from '../../state/gameStore';
import { input } from '../core/input';
import { playClock } from '../core/playClock';
import { balanceRuntime, playerRuntime } from '../core/runtime';
import { BALANCE, loadDifficulty, stepBalance } from '../minigames/balance';
import { gaussian } from '../minigames/rng';
import { getGameServices, hasGameServices } from '../services';

const DROP_RECOVERY = 1.6;
const gauss = () => gaussian(Math.random);
const wrap = (a: number) => Math.atan2(Math.sin(a), Math.cos(a));

/**
 * Balance of a heavy load (a full carton, a stack of parcels) while the player walks with it: Q / R
 * keep it level. If it falls, the player picks it up again (a short action) and the job loses points.
 */
export function BalanceSystem() {
  const prevHeading = useRef(playerRuntime.heading);
  useFrame((_, raw) => {
    const dt = Math.min(raw, 0.05);
    if (!hasGameServices() || dt <= 0 || playClock.paused) return;
    const store = useGameStore.getState();
    const { playerWork, score } = getGameServices();
    const b = balanceRuntime;
    const driver = playerRuntime.driver;
    const turnRate = wrap(playerRuntime.heading - prevHeading.current) / dt;
    prevHeading.current = playerRuntime.heading;
    b.dropped = Math.max(0, b.dropped - dt);

    const load = store.phase === 'playing' ? playerWork.load() : null;
    driver.stack = load?.count ?? 1;
    const difficulty = load && config.minigames ? loadDifficulty(load.weightKg, load.count) : 0;
    if (!load || difficulty < BALANCE.minDifficulty) {
      b.tilt = 0;
      b.vel = 0;
      b.difficulty = 0;
      driver.tilt = 0;
      store.setBalance(null);
      return;
    }
    b.difficulty = difficulty;
    store.setBalance({ label: load.label, weightKg: Math.round(load.weightKg * 10) / 10, count: load.count });

    // Working at a station (or playing its mini-game): the load rests on the table / in the arms.
    if (playerRuntime.action || store.minigame) {
      b.tilt *= Math.exp(-3 * dt);
      b.vel = 0;
      driver.tilt = b.tilt;
      return;
    }
    const fell = stepBalance(b, { lean: input.lean, speed: driver.speed, running: input.running, turnRate }, difficulty, dt, gauss);
    if (driver.speed > 0.5) score.addCarry(dt, Math.abs(b.tilt) < BALANCE.steady);
    driver.tilt = Math.max(-1, Math.min(1, b.tilt));
    if (!fell) return;

    // Dropped: pick the load up again (the player stands still for a moment).
    score.drop();
    b.tilt = 0;
    b.vel = 0;
    b.dropped = 2.2;
    store.log(`[균형] ${load.label}을(를) 떨어뜨렸어요.`);
    playerRuntime.action = { label: '떨어뜨린 짐 다시 줍기', anim: 'pick', duration: DROP_RECOVERY, elapsed: 0, face: null, finish: () => undefined };
    store.setAction({ label: '떨어뜨린 짐 다시 줍기', duration: DROP_RECOVERY });
  });
  return null;
}
