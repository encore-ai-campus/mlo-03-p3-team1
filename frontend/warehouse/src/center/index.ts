/** Connected mode (`?center=DC-01`): starts the center this tab runs. */
import { createStore } from 'zustand/vanilla';
import { config } from '../config';
import { localWms } from '../mock/localWms';
import { useGameStore } from '../state/gameStore';
import { CenterOperations } from './CenterOperations';
import { CENTERS } from './centers';
import { AdminSession } from './adminSession';
import { LedgerApi, LedgerError } from './ledgerApi';
import { LocalCenterLink, memoryStore, NETWORK_KEY, type KeyValueStore } from './link';
import { LiveStock } from './liveStock';
import { centerKey, restoreCenter, saveCenter } from './persistence';

const TICK_MS = 500;
const SAVE_MS = 2000;
const SYNC_MS = 30_000;
/** A page being reloaded needs a moment to give its lock back. */
const LOCK_WAIT_MS = 2500;

let operations: CenterOperations | null = null;
let live: LiveStock | null = null;
let saving = true;

/** null in free play. */
export const getCenter = (): CenterOperations | null => operations;
/** Stock ledger of the running center; null in free play. */
export const getLiveStock = (): LiveStock | null => live;

/** Admin login of the center mode. */
export const session = new AdminSession();

/** What the start screen shows while a center waits for the login and the stock. */
export const connection = createStore<{ status: 'closed' | 'waiting' | 'connecting' | 'connected'; error: string | null }>()(() => ({ status: 'closed', error: null }));

/** Resolves once an admin is signed in and the ledger answered. Every successful check tries again. */
function openLedger(centerId: string, link: LocalCenterLink, storage: KeyValueStore): Promise<LiveStock> {
  return new Promise((resolve) => {
    const connect = async () => {
      if (connection.getState().status !== 'waiting') return;
      connection.setState({ status: 'connecting', error: null });
      try {
        const stock = new LiveStock(centerId, new LedgerApi(session), link, localWms, storage);
        await stock.connect();
        stop();
        session.pin();
        connection.setState({ status: 'connected' });
        resolve(stock);
      } catch (err) {
        connection.setState({ status: 'waiting', error: err instanceof LedgerError ? err.message : '재고를 불러오지 못했어요.' });
      }
    };
    const stop = session.store.subscribe((s, before) => {
      if (s.status === 'ok' && before.status !== 'ok') void connect();
    });
    connection.setState({ status: 'waiting', error: null });
    session.watch();
    void session.check();
  });
}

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

/** Call after the WMS was loaded. Waits for the admin login; resolves false when the center is open in another tab. */
export async function startCenter(): Promise<boolean> {
  const center = config.center;
  if (!center) return true;
  if (!(await claimTab(center.id))) return false;
  const storage = browserStore();
  const link = new LocalCenterLink(storage);
  const stock = await openLedger(center.id, link, storage);
  // Signed in again, or back in this tab: the stock on screen may be old.
  session.store.subscribe((s, before) => {
    if (s.status !== 'ok' || before.status === 'ok') return;
    void stock.sync();
    void stock.loadMovements();
  });
  restoreCenter(storage, center.id, localWms, link.list(), Date.now() / 1000);
  stock.fillRacks();
  live = stock;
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
  setInterval(() => {
    if (!document.hidden && session.store.getState().status === 'ok') void stock.sync();
  }, SYNC_MS);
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

/** Forgets every truck and all work in progress. The stock ledger keeps what was registered. */
export function resetNetwork(): void {
  saving = false;
  for (const key of [NETWORK_KEY, ...CENTERS.map((c) => centerKey(c.id))]) window.localStorage.removeItem(key);
  window.location.reload();
}
