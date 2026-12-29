import { useEffect, useRef } from 'react';
import { useStore } from 'zustand';
import { connection, session } from '../../center';
import { input, releasePointer } from '../../game/core/input';
import { playClock } from '../../game/core/playClock';
import { useGameStore } from '../../state/gameStore';
import { LoginActions, RetryButton } from './SessionActions';

/** Covers a running center while it is not certain that its admin is signed in. The game keeps its state. */
export function SessionLock() {
  const running = useStore(connection, (s) => s.status === 'connected');
  const locked = useStore(session.store, (s) => s.status !== 'ok');
  return running && locked ? <Lock /> : null;
}

/** The dialog stops the mouse only: game keys are listened to on the window. */
function stopKeys(e: KeyboardEvent) {
  e.stopImmediatePropagation();
  if (e.code === 'Escape') e.preventDefault();
}

function Lock() {
  const { status, admin } = useStore(session.store);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const focused = document.activeElement as HTMLElement | null;
    dialog.current?.showModal();
    releasePointer();
    input.enabled = false;
    playClock.pause();
    window.addEventListener('keydown', stopKeys, true);
    return () => {
      window.removeEventListener('keydown', stopKeys, true);
      playClock.resume();
      input.enabled = useGameStore.getState().phase === 'playing';
      focused?.focus?.();
    };
  }, []);
  return (
    <dialog ref={dialog} className={`session-lock ${status}`} aria-label="로그인 확인" onCancel={(e) => e.preventDefault()}>
      {status === 'signed-out' && (
        <>
          <h2>로그인이 필요해요</h2>
          <p>{admin?.name}님으로 다시 로그인하면 하던 작업을 이어서 할 수 있어요.</p>
          <LoginActions />
        </>
      )}
      {status === 'failed' && (
        <>
          <h2>로그인 상태를 확인하지 못했어요</h2>
          <p>서버에 연결되면 하던 작업을 이어서 할 수 있어요.</p>
          <RetryButton />
        </>
      )}
      {status === 'refused' && (
        <>
          <h2>재고 서버가 로그인을 받아들이지 않아요</h2>
          <p>로그인은 유효하지만 재고를 불러올 수 없어 자동 조회를 멈췄어요. 다시 시도해도 같으면 서버 담당자에게 알려 주세요.</p>
          <RetryButton />
        </>
      )}
      {status === 'changed' && (
        <>
          <h2>다른 관리자로 로그인되어 있어요</h2>
          <p>지금 로그인한 관리자로 이 센터를 다시 시작하세요. 진행 중이던 트럭과 작업은 저장되어 있어요.</p>
          <button className="pda-button" type="button" onClick={() => window.location.reload()}>
            다시 시작
          </button>
        </>
      )}
    </dialog>
  );
}
