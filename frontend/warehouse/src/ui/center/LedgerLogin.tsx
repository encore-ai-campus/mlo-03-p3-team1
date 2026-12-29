import { useStore } from 'zustand';
import { connection, session } from '../../center';
import { LoginActions, RetryButton } from './SessionActions';

/** Start screen of a center: opens the stock ledger with the login of the admin site. */
export function LedgerLogin() {
  const { status, error } = useStore(connection);
  const { status: login, admin } = useStore(session.store);
  if (status === 'connected') return <p className="ledger-state">✅ {admin?.name}님으로 실제 재고와 연결됐어요.</p>;
  if (login === 'checking' || status !== 'waiting' || (login === 'ok' && !error)) return <p className="ledger-state">재고를 연결하고 있어요…</p>;
  return (
    <div className="ledger-login" role="alert">
      <p className="start-blocked">
        {login === 'signed-out' ? '센터를 운영하려면 관리자 로그인이 필요해요.' : login === 'failed' ? '로그인 상태를 확인하지 못했어요.' : login === 'refused' ? '재고 서버가 로그인을 받아들이지 않아요. 다시 시도해도 같으면 서버 담당자에게 알려 주세요.' : error}
      </p>
      {login === 'signed-out' ? <LoginActions /> : <RetryButton />}
    </div>
  );
}
