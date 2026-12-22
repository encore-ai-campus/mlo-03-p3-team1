import { startCenter } from './center';
import { config } from './config';
import './game/kit/custom';
import { loadKit } from './game/kit/kitAssets';
import { initGameServices } from './game/services';
import { localWms } from './mock/localWms';
import { loadSeedDataset } from './mock/seed';
import { useGameStore } from './state/gameStore';

let booting: Promise<void> | null = null;

/**
 * Loads the 3D models and the stock, then starts the NPC / player work. Free play uses the bundled seed
 * data; a center uses the stock ledger, so its sample products and stock are left out.
 */
export function bootstrap(): Promise<void> {
  if (!booting) booting = run();
  return booting;
}

async function run(): Promise<void> {
  const kit = loadKit();
  const dataset = loadSeedDataset();
  localWms.getState().load(config.center ? { ...dataset, products: [], inventory: [] } : dataset, { connected: config.center !== null });
  if (!(await startCenter())) {
    useGameStore.getState().block(`${config.center?.name}는 이미 다른 탭에서 운영 중이에요. 그 탭을 닫고 새로고침하세요.`);
    return;
  }
  initGameServices(dataset.npcs, config.npcCount);
  await kit;
  useGameStore.getState().setPhase('ready');
}
