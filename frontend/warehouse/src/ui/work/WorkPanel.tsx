import { useEffect, useRef } from 'react';
import { playerRuntime } from '../../game/core/runtime';
import { PLAYER_JOB_LABEL, type WorkView } from '../../game/work/PlayerWork';
import { useGameStore } from '../../state/gameStore';

/** Where each kind of work starts (empty hands + E). */
export const WORK_STARTS: [string, string][] = [
  ['입고 검수', '입고 도크 팔레트 (A 입고 구역)'],
  ['적치', '적치 대기 팔레트 (B 검수 구역 동쪽)'],
  ['피킹', '피킹 카트 보관소 (D 피킹 구역)'],
  ['포장', 'PACK-IN 토트 랙 (E 포장 구역)'],
  ['출고', '분류 라인 끝 (F 출고 구역)'],
];

export function WorkSteps({ work }: { work: WorkView }) {
  const current = work.steps.findIndex((s) => !s.done);
  return (
    <ol className="work-steps">
      {work.steps.map((s, i) => (
        <li key={i} className={s.done ? 'done' : i === current ? 'current' : ''}>
          {s.label}
        </li>
      ))}
    </ol>
  );
}

/** HUD card (right column): the player's current work and the next station to go to. */
export function WorkPanel() {
  const work = useGameStore((s) => s.work);
  const checkedIn = useGameStore((s) => s.worker.checkedIn);
  const minimap = useGameStore((s) => s.minimapOpen);
  const done = useGameStore((s) => s.workDone);
  const className = `panel work-panel${minimap ? '' : ' work-panel-top'}`;

  if (!work) {
    if (!checkedIn) return null;
    return (
      <div className={className}>
        <div className="row between">
          <strong>내 작업</strong>
          <span className="muted small">완료 {done}건</span>
        </div>
        <div className="small muted">손이 비어 있어요. 아래 위치에서 E로 작업을 시작하세요.</div>
        <ul className="work-starts small">
          {WORK_STARTS.map(([job, where]) => (
            <li key={job}>
              <b>{job}</b> {where}
            </li>
          ))}
        </ul>
      </div>
    );
  }
  return (
    <div className={className}>
      <div className="row between">
        <strong>내 작업 · {PLAYER_JOB_LABEL[work.type]}</strong>
        <span className="badge badge-live">진행 중</span>
      </div>
      <div className="work-title">{work.title}</div>
      <WorkSteps work={work} />
      <div className="work-next">▶ {work.next}</div>
      <div className="muted small">취소: F › 작업 지시</div>
    </div>
  );
}

/** Progress bar of the timed work action (scan, pick, inspect, pack…). */
export function ActionProgress() {
  const action = useGameStore((s) => (s.minigame ? null : s.action));
  const bar = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!action) return;
    let raf = 0;
    const loop = () => {
      const a = playerRuntime.action;
      if (bar.current && a) bar.current.style.width = `${Math.min(100, (a.elapsed / a.duration) * 100)}%`;
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [action]);
  if (!action) return null;
  return (
    <div className="panel action-progress">
      <span>{action.label}</span>
      <div className="bar">
        <div ref={bar} className="bar-fill no-anim" style={{ width: '0%' }} />
      </div>
    </div>
  );
}
