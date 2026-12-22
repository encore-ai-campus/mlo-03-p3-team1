import { useState, type FormEvent } from 'react';
import { useStore } from 'zustand';
import { connection, submitKeys } from '../../center';

/** Start screen of a center: the keys of the stock ledger. They are kept in memory only. */
export function LedgerLogin() {
  const { status, error } = useStore(connection);
  const [readKey, setReadKey] = useState('');
  const [adminToken, setAdminToken] = useState('');
  if (status === 'connected') return <p className="ledger-state">✅ 실제 재고와 연결됐어요.</p>;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void submitKeys({ readKey: readKey.trim(), adminToken: adminToken.trim() });
  };
  return (
    <form className="ledger-login" onSubmit={submit}>
      <label>
        재고 조회 키
        <input className="pda-input" type="password" autoComplete="off" value={readKey} onChange={(e) => setReadKey(e.target.value)} />
      </label>
      <label>
        관리자 토큰
        <input className="pda-input" type="password" autoComplete="off" value={adminToken} onChange={(e) => setAdminToken(e.target.value)} />
      </label>
      <button className="pda-button" type="submit" disabled={status !== 'waiting' || !readKey.trim() || !adminToken.trim()}>
        {status === 'connecting' ? '연결 중…' : '재고 연결'}
      </button>
      {error && (
        <p className="start-blocked" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}
