/** Connected mode (`?center=DC-01`): starts the center this tab runs. */
import { createStore } from 'zustand/vanilla';
import { config } from '../config';
import { localWms } from '../mock/localWms';
import { useGameStore } from '../state/gameStore';
import { CenterOperations } from './CenterOperations';
import { CENTERS } from './centers';
import { AdminSession } from './adminSession';
import { LedgerApi } from './ledgerApi';
import { LocalCenterLink, memoryStore, NETWORK_KEY, type KeyValueStore } from './link';
import { LiveOrders } from './liveOrders';
import { LiveStock } from './liveStock';
import { openLedger, type Connection } from './openLedger';
import { centerKey, restoreCenter, saveCenter } from './persistence';

const TICK_MS = 500;
const SAVE_MS = 2000;
const SYNC_MS = 30_000;
/** A page being reloaded needs a moment to give its lock back. */
const LOCK_WAIT_MS = 2500;

let operations: CenterOperations | null = null;
let live: LiveStock | null = null;
let orders: LiveOrders | null = null;
let saving = true;

/** null in free play. */
export const getCenter = (): CenterOperations | null => operations;
/** Stock ledger of the running center; null in free play. */
export const getLiveStock = (): LiveStock | null => live;
/** Real orders of the running center, off until the user starts them; null in free play. */
export const getLiveOrders = (): LiveOrders | null => orders;

/** Admin login of the center mode. */
export const session = new AdminSession();

/** What the start screen shows while a center waits for the login and the stock. */
export const connection = createStore<Connection>()(() => ({ status: 'closed', error: null }));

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
  const api = new LedgerApi(session);
  const opening = openLedger(
    session,
    async (signal) => {
      const loaded = new LiveStock(center.id, api, link, localWms, storage, undefined, () => session.ok);
      await loaded.connect(signal);
      return loaded;
    },
    (c) => connection.setState(c),
  );
  session.watch();
  void session.check();
  const stock = await opening;
  // Signed in again, or back in this tab: the stock on screen may be old.
  session.store.subscribe((s, before) => {
    if (s.status !== 'ok' || before.status === 'ok') return;
    void stock.sync();
    void stock.loadMovements();
  });
  restoreCenter(storage, center.id, localWms, link.list(), Date.now() / 1000);
  stock.fillRacks();
  void stock.loadCatalog();
  live = stock;
  const save = () => {
    if (!saving) return;
    try {
      saveCenter(storage, center.id, localWms);
    } catch (err) {
      console.warn('[center] could not save', err);
    }
  };
  const notify = (message: string, tone: 'info' | 'success' | 'warn') => {
    const store = useGameStore.getState();
    if (store.phase === 'playing') store.toast(message, tone);
    store.log(message);
  };
  const ops = new CenterOperations(center, link, localWms, { save, notify });
  operations = ops;
  const shipping = new LiveOrders(center.id, api, localWms, {
    show: (sku) => stock.show(sku),
    shipped: (lines) => stock.shipped(lines),
    setParcelTruck: (wanted) => ops.setParcelTruck(wanted),
    parcelTruckReady: () => ops.parcelTruckReady(),
    signedIn: () => session.ok,
    visible: () => !document.hidden,
    checkLogin: () => {
      if (session.store.getState().status === 'failed') void session.check();
    },
    notify,
  });
  orders = shipping;
  ops.tick();
  setInterval(() => {
    ops.tick();
    void shipping.tick();
  }, TICK_MS);
  setInterval(() => {
    if (!document.hidden) void stock.sync();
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
