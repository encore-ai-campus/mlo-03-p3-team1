import { afterEach, describe, expect, it, vi } from 'vitest';
import { AdminSession } from './adminSession';

const A = { admin_id: 1, name: '홍길동', expires_in: 3600 };
const B = { ...A, admin_id: 2 }; // same name, another person

/** The login API; `who` null = signed out, `down` = no connection. */
function server(who: object | null = A) {
  const s = { who, down: false, calls: 0 };
  const session = new AdminSession(async (url, init) => {
    s.calls += 1;
    expect(url).toBe('/api/v1/admin/auth/session');
    expect(init.method).toBe('GET');
    if (s.down) throw new TypeError('Failed to fetch');
    return new Response(JSON.stringify(s.who ? { success: true, data: s.who } : { success: false }), { status: s.who ? 200 : 401 });
  });
  return { s, session, status: () => session.store.getState().status };
}

afterEach(() => vi.useRealTimers());

describe('admin session', () => {
  it('tells signed in, signed out and no connection apart', async () => {
    const { s, session, status } = server();
    expect(status()).toBe('checking');
    expect(await session.check()).toBe('ok');
    expect(session.store.getState().admin).toEqual({ id: 1, name: '홍길동' });
    s.who = null;
    expect(await session.check()).toBe('signed-out');
    s.down = true;
    expect(await session.check()).toBe('failed');
    expect(status()).toBe('failed');
    session.stop();
  });

  it('does not trust an answer without the admin number or the time left', async () => {
    for (const old of [{ name: '홍길동' }, { admin_id: 1, name: '홍길동' }, { name: '홍길동', expires_in: 3600 }]) {
      const { session } = server(old);
      expect(await session.check()).toBe('failed');
      session.stop();
    }
  });

  it('goes on with the same admin; another one, even of the same name, has to start over', async () => {
    const { s, session, status } = server(B);
    await session.check();
    s.who = A; // before the center runs, whoever signs in may open it
    expect(await session.check()).toBe('ok');
    session.pin();
    s.who = B;
    expect(await session.check()).toBe('changed');
    s.who = null;
    expect(await session.check()).toBe('signed-out');
    s.who = A;
    expect(await session.check()).toBe('ok');
    expect(status()).toBe('ok');
    session.stop();
  });

  it('covers the screen while it checks, but not right before a change', async () => {
    const { session, status } = server();
    await session.check();
    const before = session.confirm();
    expect(status()).toBe('ok');
    await before;
    const back = session.check();
    expect(status()).toBe('checking');
    await back;
    session.stop();
  });

  it('refuses a change unless the same admin is signed in', async () => {
    const { s, session, status } = server();
    await session.check();
    session.pin();
    await session.confirm();
    for (const [who, down, expected] of [[B, false, 'changed'], [null, false, 'signed-out'], [A, true, 'failed']] as const) {
      Object.assign(s, { who, down });
      await expect(session.confirm()).rejects.toMatchObject({ uncertain: false, message: expect.stringContaining('등록하지 않았어요') });
      expect(status()).toBe(expected);
    }
    session.stop();
  });

  it('checks once when the ledger refuses the login', async () => {
    const { s, session, status } = server();
    await session.check();
    s.who = null;
    session.refused();
    expect(status()).toBe('checking');
    await vi.waitFor(() => expect(status()).toBe('signed-out'));
    session.refused(); // answers of other reads: the center is covered already
    expect(status()).toBe('signed-out');
    expect(s.calls).toBe(2);
  });

  it('checks again when the login runs out', async () => {
    vi.useFakeTimers();
    const { s, session, status } = server();
    await session.check();
    s.who = null;
    await vi.advanceTimersByTimeAsync(3_599_000);
    expect(status()).toBe('ok');
    await vi.advanceTimersByTimeAsync(1_000);
    expect(status()).toBe('signed-out');
    expect(s.calls).toBe(2);
  });

  it('keeps the latest of overlapping checks, and a logout from another tab', async () => {
    const answers: ((r: Response) => void)[] = [];
    const session = new AdminSession(() => new Promise((r) => answers.push(r)));
    const ok = () => new Response(JSON.stringify({ success: true, data: A }), { status: 200 });
    const first = session.check();
    const second = session.check();
    answers[1](ok());
    await second;
    answers[0](new Response('{}', { status: 401 }));
    await first;
    expect(session.store.getState().status).toBe('ok');
    const late = session.check();
    session.signedOut();
    answers[2](ok());
    await late;
    expect(session.store.getState().status).toBe('signed-out');
    session.stop();
  });
});
