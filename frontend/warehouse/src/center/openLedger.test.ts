import { describe, expect, it } from 'vitest';
import { AdminSession } from './adminSession';
import { LedgerError } from './ledgerApi';
import { openLedger, type Connection } from './openLedger';

function world() {
  const w = { who: 1 as number | null, shown: null as Connection | null, loads: [] as { done: (v: string) => void; fail: (e: unknown) => void; signal: AbortSignal }[] };
  const session = new AdminSession(async () => new Response(JSON.stringify({ success: true, data: { admin_id: w.who, name: '홍길동', expires_in: 3600 } }), { status: w.who ? 200 : 401 }));
  const opened: string[] = [];
  void openLedger(session, (signal) => new Promise<string>((done, fail) => w.loads.push({ done, fail, signal })), (c) => (w.shown = c)).then((v) => opened.push(v));
  const settle = () => new Promise((r) => setTimeout(r));
  return { w, session, opened, settle };
}

describe('opening the ledger', () => {
  it('drops what was loaded while the admin changed, and stays with the one it was opened for', async () => {
    const { w, session, opened, settle } = world();
    await session.check();
    w.who = 2;
    await session.check();
    expect(w.loads).toHaveLength(2);
    w.loads[0].done('for 1');
    await settle();
    expect([opened, w.shown?.status]).toEqual([[], 'connecting']);
    w.loads[1].done('for 2');
    await settle();
    expect([opened, w.shown?.status]).toEqual([['for 2'], 'connected']);
    w.who = 1;
    expect(await session.check()).toBe('changed');
    session.stop();
  });

  it('does not open after a logout; an error of the ledger can be tried again', async () => {
    const { w, session, opened, settle } = world();
    await session.check();
    session.signedOut();
    w.loads[0].done('too late');
    await settle();
    expect([opened, w.shown]).toEqual([[], { status: 'waiting', error: null }]);
    await session.check();
    w.loads[1].fail(new LedgerError('잠시 후 다시', true));
    await settle();
    expect(w.shown).toEqual({ status: 'waiting', error: '잠시 후 다시' });
    await session.check();
    w.loads[2].done('stock');
    await settle();
    expect(opened).toEqual(['stock']);
    session.stop();
  });

  it('cancels what it was loading when it starts over or the admin signs out, not what it opened with', async () => {
    const { w, session, opened, settle } = world();
    const canceled = () => w.loads.map((l) => l.signal.aborted);
    await session.check();
    expect(canceled()).toEqual([false]);
    await session.check(); // back in this tab, or signed in again in another one
    expect(canceled()).toEqual([true, false]);
    session.signedOut();
    expect(canceled()).toEqual([true, true]);
    await session.check();
    w.loads[2].done('stock');
    await settle();
    await session.check();
    expect([opened, canceled()]).toEqual([['stock'], [true, true, false]]);
    session.stop();
  });

  it('cancels the rest of a try that failed, and nothing of the next one when it fails late', async () => {
    const { w, session, settle } = world();
    const canceled = () => w.loads.map((l) => l.signal.aborted);
    await session.check();
    w.loads[0].fail(new LedgerError('이력 오류', true)); // the stock may still be on its way
    await settle();
    expect([canceled(), w.shown?.error]).toEqual([[true], '이력 오류']);
    await session.check();
    await session.check();
    w.loads[1].fail(new LedgerError('늦은 오류', true));
    await settle();
    expect([canceled(), w.shown]).toEqual([[true, true, false], { status: 'connecting', error: null }]);
    session.stop();
  });
});
