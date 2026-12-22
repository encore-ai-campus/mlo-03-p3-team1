import { useStore } from 'zustand';
import { connection } from '../center';
import { config } from '../config';
import { input, lockPointer } from '../game/core/input';
import { CenterPicker } from './center/CenterViews';
import { LedgerLogin } from './center/LedgerLogin';
import { useGameStore } from '../state/gameStore';

/** Title screen shown over the (already running) 3D world. */
export function StartScreen() {
  const phase = useGameStore((s) => s.phase);
  const blocked = useGameStore((s) => s.blocked);
  const setPhase = useGameStore((s) => s.setPhase);
  const needsKeys = useStore(connection, (s) => s.status === 'waiting');
  if (phase === 'playing') return null;
  const ready = phase === 'ready';

  const start = () => {
    input.enabled = true;
    setPhase('playing');
    const store = useGameStore.getState();
    store.toast('출근 첫날입니다! 직원 출입구 옆 출근 체크기에서 E를 눌러 출근하세요.', 'info');
    store.log('물류센터 접속');
    lockPointer(document.querySelector('canvas'));
  };

  return (
    <div className="start-screen">
      <div className="start-card">
        <div className="start-kicker">Multiplayer Warehouse Simulation Platform</div>
        <h1>VIRTUAL WAREHOUSE</h1>
        <p className="start-sub">가상 물류센터 통합 운영 플랫폼 · Milestone 1 “Walkable Warehouse”</p>
        <div className="start-grid">
          <div>
            <strong>조작</strong>
            <ul>
              <li>
                <kbd>WASD</kbd> 이동 · <kbd>Shift</kbd> 달리기 · <kbd>Space</kbd> 점프
              </li>
              <li>마우스 시점 회전 (화면 클릭 / 드래그) · 휠 줌</li>
              <li>
                <kbd>E</kbd> 상호작용 · <kbd>F</kbd> PDA · <kbd>Tab</kbd> 작업 현황 · <kbd>M</kbd> 미니맵
              </li>
            </ul>
          </div>
          <div>
            <strong>오늘의 현장</strong>
            <ul>
              <li>120m × 90m 물류센터 · 8개 구역</li>
              <li>보관 로케이션 400개 · {config.center ? '실제 재고 상위 30종 진열' : '상품 30종'}</li>
              <li>NPC 동료 {config.npcCount}명이 입고→적치→피킹→포장→출고 수행</li>
            </ul>
          </div>
        </div>
        <CenterPicker />
        {config.center && !blocked && <LedgerLogin />}
        {blocked && <p className="start-blocked">{blocked}</p>}
        <button className="start-button" disabled={!ready} onClick={start}>
          {ready ? (config.center ? `${config.center.name}로 출근하기` : '출근하기') : blocked ? '시작할 수 없어요' : needsKeys ? '재고를 먼저 연결하세요' : '물류센터 준비 중…'}
        </button>
      </div>
    </div>
  );
}
