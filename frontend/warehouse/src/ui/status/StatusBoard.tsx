import { useStore } from 'zustand';
import { JOB_META } from '../../domain/types';
import { NPC_STATE_LABEL, type NpcState } from '../../game/npc/types';
import { comboMultiplier } from '../../game/score/ScoreBook';
import { PLAYER_JOB_LABEL, type PlayerJobType } from '../../game/work/PlayerWork';
import { zoneById } from '../../game/world/layoutData';
import { localWms } from '../../mock/localWms';
import { useGameStore } from '../../state/gameStore';
import { JOB_GRADE_COLOR } from '../score/ScoreHud';

const STATE_CLASS: Partial<Record<NpcState, string>> = {
  WORKING: 'st-work',
  MOVING: 'st-move',
  RETURNING: 'st-move',
  RESTING: 'st-rest',
  ERROR: 'st-error',
  INTERACTING: 'st-talk',
};

/** Tab: live operations board — flow KPIs, queues, NPC states and the latest domain events. */
export function StatusBoard() {
  const open = useGameStore((s) => s.statusOpen);
  const npcs = useGameStore((s) => s.npcs);
  const close = useGameStore((s) => s.setStatusOpen);
  const counters = useStore(localWms, (s) => s.counters);
  const events = useStore(localWms, (s) => s.events);
  const putaway = useStore(localWms, (s) => s.putawayQueue.length);
  const pack = useStore(localWms, (s) => s.packQueue.filter((e) => !e.taken).length);
  const ship = useStore(localWms, (s) => s.shipQueue.filter((e) => !e.taken).length);
  const work = useGameStore((s) => s.work);
  const workDone = useGameStore((s) => s.workDone);
  const zone = useGameStore((s) => s.zone);
  const score = useGameStore((s) => s.score);
  if (!open) return null;

  const kpis: [string, string, string][] = [
    ['입고 검수', `${counters.receivedCartons}박스`, `${counters.receivedUnits.toLocaleString()}개`],
    ['적치 완료', `${counters.putawayCartons}박스`, `대기 ${putaway}`],
    ['피킹 완료', `${counters.pickedOrders}건`, `${counters.pickedUnits}개`],
    ['포장 완료', `${counters.packedOrders}건`, `PACK-IN 대기 ${pack}`],
    ['출고 완료', `${counters.shippedOrders}건`, `분류 대기 ${ship}`],
  ];

  return (
    <div className="overlay" onClick={() => close(false)}>
      <div className="panel status-board" onClick={(e) => e.stopPropagation()}>
        <div className="row between">
          <h2>물류센터 작업 현황</h2>
          <span className="muted small">Tab / Esc 닫기</span>
        </div>
        <div className="kpis">
          {kpis.map(([label, value, sub]) => (
            <div key={label} className="kpi">
              <span className="muted small">{label}</span>
              <strong>{value}</strong>
              <span className="muted small">{sub}</span>
            </div>
          ))}
        </div>
        <div className="my-score" data-score={score.total}>
          <div className="my-score-total">
            <span className="muted small">내 작업 점수</span>
            <strong>{score.total.toLocaleString()}</strong>
            <span className="muted small">
              최고 {score.best.toLocaleString()} · 콤보 {score.combo} (×{comboMultiplier(score.combo).toFixed(1)})
            </span>
          </div>
          <table className="score-table">
            <thead>
              <tr>
                <th>작업</th>
                <th>건수</th>
                <th>점수</th>
                <th>최고 등급</th>
              </tr>
            </thead>
            <tbody>
              {(Object.keys(PLAYER_JOB_LABEL) as PlayerJobType[]).map((type) => {
                const st = score.stats?.[type];
                return (
                  <tr key={type}>
                    <td>{PLAYER_JOB_LABEL[type]}</td>
                    <td>{st?.count ?? 0}</td>
                    <td>{(st?.points ?? 0).toLocaleString()}</td>
                    <td>{st?.best ? <strong style={{ color: JOB_GRADE_COLOR[st.best] }}>{st.best}</strong> : <span className="muted">-</span>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <ul className="score-recent">
            {score.history.slice(0, 6).map((j) => (
              <li key={j.id}>
                <span className="job-grade small-grade" style={{ background: JOB_GRADE_COLOR[j.grade] }}>
                  {j.grade}
                </span>
                <span>{j.title}</span>
                <span className="muted">+{j.total}</span>
              </li>
            ))}
            {score.history.length === 0 && <li className="muted">작업을 끝내면 여기에 등급이 쌓여요. 미니게임 정확도 · 균형 · 속도 · 실수로 채점돼요.</li>}
          </ul>
        </div>
        <div className="status-grid">
          <table className="npc-table">
            <thead>
              <tr>
                <th>직원</th>
                <th>직무</th>
                <th>상태</th>
                <th>현재 작업</th>
                <th>위치</th>
                <th>처리</th>
              </tr>
            </thead>
            <tbody>
              <tr className="me-row">
                <td>
                  <strong>나</strong>
                  <div className="muted small">WORKER-001</div>
                </td>
                <td>
                  <span className="job-dot" style={{ background: '#ff8a1f' }} />
                  신입 직원
                </td>
                <td>
                  <span className={`state ${work ? 'st-work' : ''}`}>{work ? '작업 중' : '대기'}</span>
                </td>
                <td>
                  <div>{work?.title ?? '-'}</div>
                  <div className="muted small">{work?.next ?? ''}</div>
                </td>
                <td>{zone ? zoneById(zone).name : '통로'}</td>
                <td>{workDone}</td>
              </tr>
              {npcs.map((n) => (
                <tr key={n.code}>
                  <td>
                    <strong>{n.name}</strong>
                    <div className="muted small">{n.code}</div>
                  </td>
                  <td>
                    <span className="job-dot" style={{ background: JOB_META[n.job].vest }} />
                    {JOB_META[n.job].name}
                  </td>
                  <td>
                    <span className={`state ${STATE_CLASS[n.state] ?? ''}`}>{NPC_STATE_LABEL[n.state]}</span>
                  </td>
                  <td>
                    <div>{n.taskTitle ?? '-'}</div>
                    <div className="muted small">{n.stepLabel ?? ''}</div>
                  </td>
                  <td>{n.zone ? zoneById(n.zone).name : '통로'}</td>
                  <td>{n.completed}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="events">
            <strong className="small">최근 이벤트</strong>
            <ul>
              {events.slice(0, 12).map((e) => (
                <li key={e.eventId}>
                  <code>{e.eventType}</code>
                  <span className="muted">{e.aggregateId}</span>
                </li>
              ))}
              {events.length === 0 && <li className="muted">아직 이벤트가 없어요.</li>}
            </ul>
          </div>
        </div>
        <p className="muted small">
          작업 결과는 브라우저 안에서만 유지됩니다 (새로고침하면 초기화).
        </p>
      </div>
    </div>
  );
}
