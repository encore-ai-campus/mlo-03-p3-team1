import { useEffect, useRef } from 'react';
import { balanceRuntime } from '../../game/core/runtime';
import { BALANCE } from '../../game/minigames/balance';
import { GRADE_LABEL } from '../../game/minigames/types';
import { comboMultiplier, MISTAKES, type JobGrade } from '../../game/score/ScoreBook';
import { PLAYER_JOB_LABEL } from '../../game/work/PlayerWork';
import { useGameStore } from '../../state/gameStore';

export const JOB_GRADE_COLOR: Record<JobGrade, string> = { S: '#f59e0b', A: '#16a34a', B: '#2f6db5', C: '#64748b', D: '#dc2626' };

/** Score of the session (top-left, under the worker card). */
export function ScoreCard() {
  const score = useGameStore((s) => s.score);
  const last = score.history[0];
  return (
    <div className="panel score-card" data-score={score.total}>
      <div className="row between">
        <strong>작업 점수</strong>
        {score.combo > 0 ? (
          <span className="badge badge-live" title="실수 없이 B등급 이상으로 끝낸 작업 연속 횟수">
            {score.combo} 콤보 ×{comboMultiplier(score.combo).toFixed(1)}
          </span>
        ) : (
          <span className="muted small">최고 {score.best.toLocaleString()}</span>
        )}
      </div>
      <div className="score-total">{score.total.toLocaleString()}</div>
      <div className="muted small">
        {last ? (
          <>
            최근 {PLAYER_JOB_LABEL[last.type]}{' '}
            <strong style={{ color: JOB_GRADE_COLOR[last.grade] }}>{last.grade}</strong> +{last.total}
          </>
        ) : (
          '작업을 끝내면 등급과 점수를 받아요'
        )}
      </div>
    </div>
  );
}

/** Breakdown of the job just finished (bottom-right, a few seconds). */
export function JobResultCard() {
  const r = useGameStore((s) => s.jobResult);
  if (!r) return null;
  const rows: [string, string][] = [
    ['기본', `+${r.base}`],
    ...(r.games.length ? ([[`미니게임 ${r.games.length}개`, `+${r.skill} / ${r.skillMax}`]] as [string, string][]) : []),
    ...(r.balance !== null ? ([['균형 유지', `+${r.balance}`]] as [string, string][]) : []),
    [`속도 (${r.seconds}초)`, `+${r.speed}`],
    ...(r.penalty ? ([[r.mistakes.map((m) => MISTAKES[m].label).join(', '), `−${r.penalty}`]] as [string, string][]) : []),
    ...(r.multiplier > 1 ? ([['콤보 배율', `×${r.multiplier.toFixed(1)}`]] as [string, string][]) : []),
  ];
  return (
    <div className="panel job-result" key={r.id} data-job-grade={r.grade}>
      <div className="row between">
        <span className="small muted">{PLAYER_JOB_LABEL[r.type]} 완료</span>
        <span className="job-grade" style={{ background: JOB_GRADE_COLOR[r.grade] }}>
          {r.grade}
        </span>
      </div>
      <div className="job-result-title">{r.title}</div>
      <ul className="job-result-rows">
        {rows.map(([k, v]) => (
          <li key={k}>
            <span>{k}</span>
            <span>{v}</span>
          </li>
        ))}
      </ul>
      {r.games.length > 0 && (
        <div className="job-result-games">
          {r.games.map((g, i) => (
            <span key={i} className={`pill grade-pill grade-${g.grade}`}>
              {GRADE_LABEL[g.grade]} {g.points}
            </span>
          ))}
        </div>
      )}
      <div className="job-result-total">+{r.total.toLocaleString()}점</div>
    </div>
  );
}

/** Balance of a heavy load: a needle the player keeps in the middle with Q / R. */
export function BalanceGauge() {
  const balance = useGameStore((s) => (s.minigame ? null : s.balance));
  const needle = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!balance) return;
    let raf = 0;
    const loop = () => {
      const tilt = Math.max(-1, Math.min(1, balanceRuntime.tilt));
      if (needle.current) needle.current.style.left = `${50 + tilt * 50}%`;
      if (box.current) {
        box.current.dataset.state = balanceRuntime.dropped > 0 ? 'dropped' : Math.abs(tilt) < BALANCE.steady ? 'steady' : Math.abs(tilt) < 0.7 ? 'wobble' : 'danger';
        box.current.dataset.tilt = tilt.toFixed(2);
      }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [balance]);
  if (!balance) return null;
  return (
    <div className="panel balance-gauge" ref={box} data-state="steady">
      <div className="row between small">
        <span>
          <strong>균형</strong> · {balance.label} {balance.weightKg}kg
        </span>
        <span className="muted nowrap">
          <kbd>Q</kbd>◀ ▶<kbd>R</kbd>
        </span>
      </div>
      <div className="balance-track">
        <div className="balance-zone" style={{ left: `${50 - BALANCE.steady * 50}%`, width: `${BALANCE.steady * 100}%` }} />
        <div className="balance-needle" ref={needle} />
      </div>
      <div className="balance-msg small">
        <span className="when-steady">안정 · 이대로 이동하세요</span>
        <span className="when-wobble">흔들려요 · 바늘 반대쪽 키로 가운데로</span>
        <span className="when-danger">떨어지기 직전! 멈추면 안정돼요</span>
        <span className="when-dropped">짐을 떨어뜨렸어요 (−{MISTAKES.DROP.penalty}점)</span>
      </div>
    </div>
  );
}
