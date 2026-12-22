/**
 * The connection between the centers: transfers (stock moving on a truck) and their boxes.
 *
 * CenterLink is the part a server will take over. Until that API exists, LocalCenterLink keeps the
 * network in localStorage, so centers opened in different tabs of one browser exchange trucks.
 * Every call is idempotent per box / transfer: repeating it changes nothing.
 */
import { travelSeconds } from './centers';

/** Units in one box: the unit of loading and unloading between centers. */
export const BOX_UNITS = 20;

export type TransferStatus = 'RESERVED' | 'IN_TRANSIT' | 'ARRIVED' | 'COMPLETED';

export interface Box {
  id: string;
  sku: string;
  loaded: boolean;
  unloaded: boolean;
}

/** Times are epoch seconds. */
export interface Transfer {
  id: string;
  /** null: delivery from an outside supplier. */
  from: string | null;
  to: string;
  status: TransferStatus;
  boxes: Box[];
  createdAt: number;
  departedAt: number | null;
  arrivesAt: number | null;
  completedAt: number | null;
  /** Dock given to the truck at the origin / destination, and when it is backed up to it. */
  outDock: string | null;
  outDockAt: number | null;
  inDock: string | null;
  inDockAt: number | null;
}

export interface TransferLine {
  sku: string;
  boxes: number;
}

export interface CenterLink {
  list(): Transfer[];
  create(from: string | null, to: string, lines: TransferLine[]): Transfer;
  assignDock(id: string, side: 'out' | 'in', dock: string, dockedAt: number): void;
  /** The truck leaves by itself once its last box is loaded. */
  loadBox(id: string, boxId: string): void;
  /** The transfer is completed once its last box is unloaded. */
  unloadBox(id: string, boxId: string): void;
}

export type KeyValueStore = Pick<Storage, 'getItem' | 'setItem'>;

/** v2: boxes hold products of the stock ledger (v1 held the bundled sample products). */
export const NETWORK_KEY = 'vw.network.v2';
const KEEP_COMPLETED = 30;

interface Saved {
  seq: number;
  transfers: Transfer[];
}

export class LocalCenterLink implements CenterLink {
  constructor(
    private readonly storage: KeyValueStore,
    private readonly now: () => number = () => Date.now() / 1000,
  ) {}

  list(): Transfer[] {
    const t = this.now();
    return this.read().transfers.map((x) => (x.status === 'IN_TRANSIT' && x.arrivesAt !== null && x.arrivesAt <= t ? { ...x, status: 'ARRIVED' as const } : x));
  }

  create(from: string | null, to: string, lines: TransferLine[]): Transfer {
    const data = this.read();
    const t = this.now();
    data.seq += 1;
    const id = `TR-${String(data.seq).padStart(4, '0')}`;
    const skus = lines.flatMap((l) => Array.from({ length: l.boxes }, () => l.sku));
    const supplier = from === null;
    const transfer: Transfer = {
      id,
      from,
      to,
      status: supplier ? 'IN_TRANSIT' : 'RESERVED',
      boxes: skus.map((sku, i) => ({ id: `${id}-${String(i + 1).padStart(2, '0')}`, sku, loaded: supplier, unloaded: false })),
      createdAt: t,
      departedAt: supplier ? t : null,
      arrivesAt: supplier ? t + travelSeconds(from, to) : null,
      completedAt: null,
      outDock: null,
      outDockAt: null,
      inDock: null,
      inDockAt: null,
    };
    data.transfers.push(transfer);
    this.write(data);
    return transfer;
  }

  assignDock(id: string, side: 'out' | 'in', dock: string, dockedAt: number): void {
    this.update(id, (t) => {
      if (side === 'out') {
        if (t.outDock) return false;
        t.outDock = dock;
        t.outDockAt = dockedAt;
      } else {
        if (t.inDock) return false;
        t.inDock = dock;
        t.inDockAt = dockedAt;
      }
      return true;
    });
  }

  loadBox(id: string, boxId: string): void {
    this.update(id, (t) => {
      const box = t.boxes.find((b) => b.id === boxId);
      if (t.status !== 'RESERVED' || !box || box.loaded) return false;
      box.loaded = true;
      if (t.boxes.every((b) => b.loaded)) {
        t.status = 'IN_TRANSIT';
        t.departedAt = this.now();
        t.arrivesAt = t.departedAt + travelSeconds(t.from, t.to);
      }
      return true;
    });
  }

  unloadBox(id: string, boxId: string): void {
    this.update(id, (t) => {
      const box = t.boxes.find((b) => b.id === boxId);
      const arrived = t.status === 'IN_TRANSIT' && t.arrivesAt !== null && t.arrivesAt <= this.now();
      if (!arrived || !box || box.unloaded) return false;
      box.unloaded = true;
      if (t.boxes.every((b) => b.unloaded)) {
        t.status = 'COMPLETED';
        t.completedAt = this.now();
      }
      return true;
    });
  }

  private update(id: string, change: (t: Transfer) => boolean): void {
    const data = this.read();
    const transfer = data.transfers.find((t) => t.id === id);
    if (transfer && change(transfer)) this.write(data);
  }

  /** Always read fresh: another tab may have written since. */
  private read(): Saved {
    try {
      const saved = JSON.parse(this.storage.getItem(NETWORK_KEY) ?? 'null') as Saved | null;
      if (saved && Array.isArray(saved.transfers)) return saved;
    } catch {
      /* unreadable: start over */
    }
    return { seq: 0, transfers: [] };
  }

  private write(data: Saved): void {
    const completed = data.transfers.filter((t) => t.status === 'COMPLETED');
    const drop = new Set(completed.slice(0, Math.max(0, completed.length - KEEP_COMPLETED)).map((t) => t.id));
    this.storage.setItem(NETWORK_KEY, JSON.stringify({ seq: data.seq, transfers: data.transfers.filter((t) => !drop.has(t.id)) }));
  }
}

/** Fallback when the browser blocks localStorage (nothing is shared or kept then). */
export function memoryStore(): KeyValueStore {
  const map = new Map<string, string>();
  return { getItem: (k) => map.get(k) ?? null, setItem: (k, v) => void map.set(k, v) };
}
