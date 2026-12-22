/** Connected mode (`?center=DC-01`): starts the center this tab runs. */
import { config } from '../config';
import { localWms } from '../mock/localWms';
import { useGameStore } from '../state/gameStore';
import { CenterOperations } from './CenterOperations';
import { CENTERS } from './centers';
import { LocalCenterLink, memoryStore, NETWORK_KEY, type KeyValueStore } from './link';
import { centerKey, restoreCenter, saveCenter } from './persistence';

const TICK_MS = 500;
const SAVE_MS = 2000;
/** A page being reloaded needs a moment to give its lock back. */
const LOCK_WAIT_MS = 2500;

let operations: CenterOperations | null = null;
let saving = true;

/** null in free play. */
export const getCenter = (): CenterOperations | null => operations;

function browserStore(): KeyValueStore {
  try {
    const key = 'vw.probe';
    window.localStorage.setItem(key, '1');
    window.localStorage.removeItem(key);
    return window.localStorage;
  } catch {
    return memoryStore();
  }
}

/** One tab per center: two would overwrite each other's stock. Resolves false when another tab runs it. */
function claimTab(centerId: string): Promise<boolean> {
  if (!navigator.locks) return Promise.resolve(true);
  return new Promise((resolve) => {
    navigator.locks
      .request(`vw-center-${centerId}`, { signal: AbortSignal.timeout(LOCK_WAIT_MS) }, () => {
        resolve(true);
        return new Promise<void>(() => undefined); // held until the page closes
      })
      .catch(() => resolve(false));
  });
}

/** Call after the WMS loaded its seed data. Resolves false when the center is open in another tab. */
export async function startCenter(): Promise<boolean> {
  const center = config.center;
  if (!center) return true;
  if (!(await claimTab(center.id))) return false;
  const storage = browserStore();
  const link = new LocalCenterLink(storage);
  restoreCenter(storage, center.id, localWms, link.list(), Date.now() / 1000);
  const save = () => {
    if (!saving) return;
    try {
      saveCenter(storage, center.id, localWms);
    } catch (err) {
      console.warn('[center] could not save', err);
    }
  };
  const ops = new CenterOperations(center, link, localWms, {
    save,
    notify: (message, tone) => {
      const store = useGameStore.getState();
      if (store.phase === 'playing') store.toast(message, tone);
      store.log(message);
    },
  });
  operations = ops;
  ops.tick();
  setInterval(() => ops.tick(), TICK_MS);
  let saved = localWms.getState().queueVersion;
  setInterval(() => {
    const version = localWms.getState().queueVersion;
    if (version === saved) return;
    saved = version;
    save();
  }, SAVE_MS);
  window.addEventListener('pagehide', save);
  return true;
}

/** Back to the first day: forgets every transfer and every center's stock. */
export function resetNetwork(): void {
  saving = false;
  for (const key of [NETWORK_KEY, ...CENTERS.map((c) => centerKey(c.id))]) window.localStorage.removeItem(key);
  window.location.reload();
}
