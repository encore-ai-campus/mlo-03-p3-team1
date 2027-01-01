import { useEffect, useState } from 'react';
import { config } from '../../config';
import { zoneById } from '../../game/world/layoutData';
import { useGameStore, XP_TO_LEVEL } from '../../state/gameStore';
import { CenterCard } from '../center/CenterViews';
import { OrderCard } from '../center/OrderViews';
import { BalanceGauge, JobResultCard, ScoreCard } from '../score/ScoreHud';
import { ActionProgress, WorkPanel } from '../work/WorkPanel';

function Clock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(id);
  }, []);
  return <span className="hud-clock">{now.toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' })}</span>;
}

function WorkerCard() {
  const worker = useGameStore((s) => s.worker);
  const pct = Math.round((worker.xp / XP_TO_LEVEL) * 100);
  return (
    <div className="panel worker-card">
      <div className="row between">
        <strong>작업자 정보</strong>
        <span className="muted small">LEVEL {String(worker.level).padStart(2, '0')}</span>
      </div>
      <div className="worker-title">{worker.title}</div>
      <div className="row gap muted small">
        <span className="avatar">👷</span>
        <span>{worker.id}</span>
        <span className={worker.checkedIn ? 'pill pill-ok' : 'pill'}>{worker.checkedIn ? '출근' : '미출근'}</span>
      </div>
      <div className="bar">
        <div className="bar-fill" style={{ width: `${pct}%` }} />
      </div>
      <div className="muted small">
        경험치 {worker.xp.toLocaleString()} / {XP_TO_LEVEL.toLocaleString()}
      </div>
    </div>
  );
}

function TodayTasks() {
  const tasks = useGameStore((s) => s.tasks);
  const done = tasks.filter((t) => t.done).length;
  const next = tasks.filter((t) => !t.done).slice(0, 4);
  return (
    <div className="panel panel-dark tasks-card">
      <div className="row between">
        <strong>오늘의 작업 · 신입 교육</strong>
        <span className={`badge ${done === tasks.length ? 'badge-ok' : 'badge-live'}`}>{done === tasks.length ? '완료' : '진행 중'}</span>
      </div>
      <div className="tasks-count">
        {done} / {tasks.length}
      </div>
      <div className="bar dark">
        <div className="bar-fill" style={{ width: `${(done / tasks.length) * 100}%` }} />
      </div>
      <ul className="task-list">
        {next.map((t) => (
          <li key={t.id}>
            <span>{t.title}</span>
            <span className="muted">대기</span>
          </li>
        ))}
        {next.length === 0 && <li className="ok">모든 교육 과제를 완료했어요! 🎉</li>}
      </ul>
    </div>
  );
}

function ZoneBanner() {
  const zone = useGameStore((s) => s.zone);
  if (!zone) {
    return (
      <div className="zone-banner">
        <span className="zone-code" style={{ background: '#64748b' }}>·</span>
        <span>메인 통로</span>
      </div>
    );
  }
  const z = zoneById(zone);
  return (
    <div className="zone-banner" key={zone}>
      <span className="zone-code" style={{ background: z.accent }}>
        {z.code}
      </span>
      <span>{z.name}</span>
      <span className="muted">{z.nameEn}</span>
    </div>
  );
}

function ControlsHint() {
  return (
    <div className="panel controls-hint">
      <div>
        <kbd>W</kbd>
        <kbd>A</kbd>
        <kbd>S</kbd>
        <kbd>D</kbd> 이동 <kbd>Shift</kbd> 달리기 <kbd>Space</kbd> 점프
      </div>
      <div>
        <kbd>E</kbd> 상호작용 <kbd>F</kbd> PDA <kbd>Tab</kbd> 작업 현황 <kbd>M</kbd> 미니맵
      </div>
      <div>
        <kbd>Q</kbd>
        <kbd>R</kbd> 무거운 짐 균형 잡기
      </div>
      <div className="muted">마우스: 화면 아무 곳이나 클릭 후 시점 회전 · 휠: 줌 · Esc: 커서 해제</div>
    </div>
  );
}

/** While the cursor is free (after Esc, a panel, alt-tab): how to get mouse look back. */
function PointerHint() {
  const playing = useGameStore((s) => s.phase === 'playing' && !s.pdaOpen && !s.statusOpen && !s.minigame);
  const [locked, setLocked] = useState(() => typeof document !== 'undefined' && !!document.pointerLockElement);
  useEffect(() => {
    const sync = () => setLocked(!!document.pointerLockElement);
    document.addEventListener('pointerlockchange', sync);
    return () => document.removeEventListener('pointerlockchange', sync);
  }, []);
  if (!playing || locked) return null;
  return <div className="pointer-hint">화면을 클릭하면 마우스로 시점을 자유롭게 돌릴 수 있어요 · Esc로 커서 해제</div>;
}

export function Toasts() {
  const toasts = useGameStore((s) => s.toasts);
  const dismiss = useGameStore((s) => s.dismissToast);
  return (
    <div className="toasts">
      {toasts.map((t) => (
        <button key={t.id} className={`toast toast-${t.tone}`} onClick={() => dismiss(t.id)}>
          {t.text}
        </button>
      ))}
    </div>
  );
}

export function HUD() {
  return (
    <div className="hud">
      <div className="hud-top-left">
        <div className="brand">
          <span>VIRTUAL WAREHOUSE</span>
          <Clock />
        </div>
        <WorkerCard />
        <ScoreCard />
        {config.center ? <CenterCard /> : <TodayTasks />}
        <OrderCard />
      </div>
      <ZoneBanner />
      <WorkPanel />
      <ActionProgress />
      <BalanceGauge />
      <JobResultCard />
      <PointerHint />
      <ControlsHint />
      <Toasts />
    </div>
  );
}
