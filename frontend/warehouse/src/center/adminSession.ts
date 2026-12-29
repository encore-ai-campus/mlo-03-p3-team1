/**
 * The admin login of the center mode. The login itself happens on the admin site (same host): its cookie
 * is HttpOnly, so this page can only ask the server who is signed in.
 */
import { createStore } from 'zustand/vanilla';
import { LedgerError, type Fetch } from './ledgerApi';

/**
 * `failed`: nobody knows who is signed in (no connection, or a server without the fields below).
 * `changed`: another admin signed in while the center ran.
 */
export type SessionStatus = 'checking' | 'ok' | 'signed-out' | 'failed' | 'changed';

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

const REFUSAL: Record<Exclude<SessionStatus, 'ok'>, string> = {
  checking: '로그인 상태를 확인하고 있어 등록하지 않았어요. 잠시 후 다시 시도하세요.',
  'signed-out': '로그인이 만료되어 등록하지 않았어요. 로그인한 뒤 다시 시도하세요.',
  failed: '로그인 상태를 확인하지 못해 등록하지 않았어요. 잠시 후 다시 시도하세요.',
  changed: '다른 관리자로 로그인되어 있어 등록하지 않았어요.',
};

export class AdminSession {
  readonly store = createStore<SessionState>()(() => ({ status: 'checking', admin: null }));
  private pinned = false;
  /** Only the latest of overlapping checks changes the screen. */
  private turn = 0;
  private timer: ReturnType<typeof setTimeout> | undefined;

  constructor(private readonly fetcher: Fetch = (url, init) => fetch(url, init)) {}

  /** The center runs from now on: it stays with this admin until the page is loaded again. */
  pin(): void {
    this.pinned = true;
  }

  /** Asks the server who is signed in. The center is covered until it answers. */
  check(): Promise<SessionStatus> {
    if (this.store.getState().status !== 'checking') this.store.setState({ status: 'checking' });
    return this.ask();
  }

  /** Right before a change: throws unless the admin of this center is still signed in. */
  async confirm(): Promise<void> {
    const status = await this.ask();
    if (status !== 'ok') throw new LedgerError(REFUSAL[status], false);
  }

  /** The ledger refused the login: find out why, unless the center is covered already. */
  refused(): void {
    if (this.store.getState().status === 'ok') void this.check();
  }

  /** Another tab signed out. */
  signedOut(): void {
    this.turn += 1;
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

  private async ask(): Promise<SessionStatus> {
    const turn = (this.turn += 1);
    const { admin: known } = this.store.getState();
    const answer = await this.read();
    if (typeof answer === 'string') {
      if (turn === this.turn) this.store.setState({ status: answer });
      return answer;
    }
    // Names are not unique: only the number tells who it is.
    const status = this.pinned && known?.id !== answer.admin.id ? 'changed' : 'ok';
    if (turn === this.turn) {
      this.stop();
      this.timer = setTimeout(() => void this.check(), answer.expiresIn * 1000);
      this.store.setState(status === 'ok' ? { status, admin: answer.admin } : { status });
    }
    return status;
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
      const { data } = (await response.json()) as { data?: { admin_id?: number; name?: string; expires_in?: number } };
      if (!response.ok || !data?.admin_id || !data.expires_in) return 'failed';
      return { admin: { id: data.admin_id, name: data.name ?? '' }, expiresIn: data.expires_in };
    } catch {
      return 'failed';
    }
  }
}
