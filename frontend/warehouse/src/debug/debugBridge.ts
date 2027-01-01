import { getCenter, getLiveOrders } from '../center';
import { balanceRuntime, cameraRuntime, playerRuntime } from '../game/core/runtime';
import { miniGames } from '../game/minigames/controller';
import { getGameServices, hasGameServices } from '../game/services';
import { INTERACTABLES, SPOTS } from '../game/world/layout';
import { SLOT_BY_CODE } from '../game/world/racks';
import { localWms } from '../mock/localWms';
import { useGameStore } from '../state/gameStore';

/**
 * `window.__VW__`: read-only hooks for automated browser checks and manual debugging.
 * Enabled in dev builds or with `?debug`.
 */
export function installDebugBridge(): void {
  const bridge = {
    player: playerRuntime,
    camera: cameraRuntime,
    store: useGameStore,
    wms: localWms,
    npcs: () => (hasGameServices() ? getGameServices().npcManager.snapshots() : []),
    services: () => (hasGameServices() ? getGameServices() : null),
    center: getCenter,
    orders: getLiveOrders,
    work: () => (hasGameServices() ? getGameServices().playerWork : null),
    /** The mini-game on screen: `probe()` says where to aim / when to press, `solve(accuracy)` skips it. */
    minigame: miniGames,
    balance: balanceRuntime,
    score: () => (hasGameServices() ? getGameServices().score.book : null),
    layout: { spots: SPOTS, interactables: INTERACTABLES, slot: (code: string) => SLOT_BY_CODE.get(code) ?? null },
    teleport: (x: number, z: number) => {
      playerRuntime.teleport = { x, z };
    },
    frames: 0,
  };
  (window as unknown as { __VW__: typeof bridge }).__VW__ = bridge;
  const tick = () => {
    bridge.frames += 1;
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}
