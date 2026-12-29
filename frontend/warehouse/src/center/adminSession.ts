/**
 * The admin login of the center mode. The login itself happens on the admin site (same host): its cookie
 * is HttpOnly, so this page can only ask the server who is signed in.
 */
import { createStore } from 'zustand/vanilla';
import { LedgerError, type Fetch } from './ledgerApi';

/**
 * `failed`: nobody knows who is signed in (no connection, or a server without the fields below).
 * `changed`: another admin signed in while the center ran.
 * `refused`: the login is valid, but the ledger keeps refusing it (the servers disagree).
 */
export type SessionStatus = 'checking' | 'ok' | 'signed-out' | 'failed' | 'changed' | 'refused';

export interface Admin {
  id: number;
  name: string;
}

export interface SessionState {
  status: SessionStatus;
  /** Whoever signed in last; the center goes on with this admin only. */
  admin: Admin | null;
}

const TIMEOUT_MS = 15_000;
/** Refusals in a row of a valid login before the center stops asking by itself. */
const MAX_REFUSALS = 3;
/** Upper limit of ADMIN_SESSION_SECONDS on the server. */
const MAX_SECONDS = 86_400;

const REFUSAL: Record<Exclude<SessionStatus, 'ok'>, string> = {
  checking: '로그인 상태를 확인하고 있어 등록하지 않았어요. 잠시 후 다시 시도하세요.',
  'signed-out': '로그인이 만료되어 등록하지 않았어요. 로그인한 뒤 다시 시도하세요.',
  failed: '로그인 상태를 확인하지 못해 등록하지 않았어요. 잠시 후 다시 시도하세요.',
  changed: '다른 관리자로 로그인되어 있어 등록하지 않았어요.',
  refused: '재고 서버가 로그인을 받아들이지 않아 등록하지 않았어요.',
};

export class AdminSession {
  readonly store = createStore<SessionState>()(() => ({ status: 'checking', admin: null }));
  private pinned: number | null = null;
  /** The check that started last. Only its answer changes the screen and lets a change through. */
  private latest: Promise<SessionStatus> = Promise.resolve('checking');
  /** Refusals since the last success, by path: one kind of read may work while another does not. */
  private readonly refusals = new Map<string, number>();
  private timer: ReturnType<typeof setTimeout> | undefined;

  constructor(private readonly fetcher: Fetch = (url, init) => fetch(url, init)) {}

  /** The center runs from now on: it stays with this admin until the page is loaded again. */
  pin(adminId: number): void {
    this.pinned = adminId;
  }

  get ok(): boolean {
    return this.store.getState().status === 'ok';
  }

  /** Asks the server who is signed in. The center is covered until it answers. */
  check(): Promise<SessionStatus> {
    if (this.store.getState().status !== 'checking') this.store.setState({ status: 'checking' });
    return this.ask();
  }

  /** Right before a change: throws unless the admin of this center is still signed in. */
  async confirm(): Promise<void> {
    void this.ask();
    let asked: Promise<SessionStatus>;
    let status: SessionStatus;
    // Another check or a logout may come in between: what was learned last counts.
    do {
      asked = this.latest;
      status = await asked;
    } while (asked !== this.latest);
    if (status !== 'ok') throw new LedgerError(REFUSAL[status], false);
  }

  /**
   * The ledger refused the login: find out why, unless the center is covered already. A valid login makes
   * the center read again, so it stops after a few times; then only the user (or coming back to the tab)
   * tries again, once each time.
   */
  refused(path: string): void {
    if (!this.ok) return;
    const count = (this.refusals.get(path) ?? 0) + 1;
    this.refusals.set(path, count);
    if (count < MAX_REFUSALS) {
      void this.check();
      return;
    }
    console.warn(`[center] the ledger refused a valid login ${count} times: ${path}`);
    this.latest = Promise.resolve('refused');
    this.store.setState({ status: 'refused' });
  }

  accepted(path: string): void {
    this.refusals.delete(path);
  }

  /** Another tab signed out. */
  signedOut(): void {
    this.latest = Promise.resolve('signed-out');
    this.stop();
    this.store.setState({ status: 'signed-out' });
  }

  stop(): void {
    clearTimeout(this.timer);
  }

  /** Follows the admin site in other tabs, and checks again whenever this tab is shown. */
  watch(): void {
    if (typeof BroadcastChannel !== 'undefined') {
      new BroadcastChannel('omni-admin').onmessage = ({ data }) => {
        if (data === 'logout') this.signedOut();
        else void this.check();
      };
    }
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) void this.check();
    });
  }

  private ask(): Promise<SessionStatus> {
    const asked: Promise<SessionStatus> = this.read().then((answer) => {
      const outdated = asked !== this.latest;
      if (typeof answer === 'string') {
        if (!outdated) this.store.setState({ status: answer });
        return answer;
      }
      // Names are not unique: only the number tells who it is.
      const status = this.pinned !== null && this.pinned !== answer.admin.id ? 'changed' : 'ok';
      if (!outdated) {
        this.stop();
        this.timer = setTimeout(() => void this.check(), answer.expiresIn * 1000);
        this.store.setState(status === 'ok' ? { status, admin: answer.admin } : { status });
      }
      return status;
    });
    this.latest = asked;
    return asked;
  }

  private async read(): Promise<'signed-out' | 'failed' | { admin: Admin; expiresIn: number }> {
    try {
      const response = await this.fetcher('/api/v1/admin/auth/session', {
        method: 'GET',
        headers: { 'X-Omni-Request': '1' },
        cache: 'no-store',
        redirect: 'error',
        signal: AbortSignal.timeout(TIMEOUT_MS),
      });
      if (response.status === 401) return 'signed-out';
      const { success, data } = (await response.json()) as { success?: boolean; data?: { admin_id?: unknown; name?: unknown; expires_in?: unknown } };
      if (!response.ok || success !== true || !data) return 'failed';
      const { admin_id: id, name, expires_in: expiresIn } = data;
      if (!isWhole(id, Number.MAX_SAFE_INTEGER) || !isWhole(expiresIn, MAX_SECONDS) || typeof name !== 'string' || !name.trim()) return 'failed';
      return { admin: { id, name }, expiresIn };
    } catch {
      return 'failed';
    }
  }
}

const isWhole = (value: unknown, max: number): value is number => Number.isInteger(value) && (value as number) > 0 && (value as number) <= max;
