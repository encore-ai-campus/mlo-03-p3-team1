import type { AdminSession } from './adminSession';
import { LedgerError } from './ledgerApi';

/** What the start screen shows: `closed` in free play, `waiting` for a login or another try. */
export interface Connection {
  status: 'closed' | 'waiting' | 'connecting' | 'connected';
  error: string | null;
}

/**
 * Loads the ledger once an admin is signed in and stays with that admin. Whatever was loaded while the
 * login changed is dropped and its requests are canceled: every successful check starts over.
 */
export function openLedger<T>(session: AdminSession, load: (signal: AbortSignal) => Promise<T>, show: (connection: Connection) => void): Promise<T> {
  return new Promise((resolve) => {
    let attempt = 0;
    let reads: AbortController | undefined;
    const connect = async (adminId: number) => {
      const current = attempt;
      const own = new AbortController();
      reads = own;
      show({ status: 'connecting', error: null });
      try {
        const loaded = await load(own.signal);
        if (current !== attempt) return;
        stop();
        session.pin(adminId);
        show({ status: 'connected', error: null });
        resolve(loaded);
      } catch (err) {
        own.abort(); // one read failed: the others are not needed
        if (current === attempt) show({ status: 'waiting', error: err instanceof LedgerError ? err.message : '재고를 불러오지 못했어요.' });
      }
    };
    const stop = session.store.subscribe(({ status, admin }, before) => {
      if (status === before.status && admin?.id === before.admin?.id) return;
      attempt += 1;
      reads?.abort();
      if (status === 'ok' && admin) void connect(admin.id);
      else show({ status: 'waiting', error: null });
    });
    show({ status: 'waiting', error: null });
  });
}
