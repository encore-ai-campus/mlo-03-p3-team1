import { session } from '../../center';

/** The login page of the admin site: same host, or its own dev server (cookies ignore the port). */
const LOGIN_URL = import.meta.env.DEV ? `http://${window.location.hostname}:5174/admin/login` : '/admin/login';

/** Signs in on the admin site in a new tab: this one keeps its place and goes on by itself. */
export function LoginActions() {
  return (
    <div className="session-actions">
      <a className="pda-button" href={LOGIN_URL} target="_blank" rel="noopener">
        관리자 로그인 (새 탭)
      </a>
      <RetryButton label="로그인했어요" />
    </div>
  );
}

export function RetryButton({ label = '다시 시도' }: { label?: string }) {
  return (
    <button className="pda-button" type="button" onClick={() => void session.check()}>
      {label}
    </button>
  );
}
