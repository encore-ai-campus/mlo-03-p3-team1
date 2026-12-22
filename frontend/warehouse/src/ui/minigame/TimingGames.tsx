import { useMemo, useRef, useState } from 'react';
import { BELT, beltCartons, beltLanding, conveyorAccuracy, SLOT, slotAccuracy, slotCheck, slotMotion } from '../../game/minigames/rules';
import { makeResult, type MiniGameSpec } from '../../game/minigames/types';
import { TimeBar, useGameLoop, useProbe, useSpace, type GameProps } from './shared';

type ConveyorSpec = Extract<MiniGameSpec, { kind: 'conveyor' }>;
type SlotSpec = Extract<MiniGameSpec, { kind: 'slot' }>;

const BELT_H = 190;
const BELT_Y = 128;

/**
 * Inbound conveyor: cartons stream past under the player's box. Put it down (Space / click) when a gap
 * is under it — on a carton it bounces back (a jam on a real belt) and the player tries again.
 */
export function ConveyorGame({ spec, onDone }: GameProps<ConveyorSpec>) {
  const cartons = useMemo(() => beltCartons(spec.seed), [spec]);
  const g = useRef({ dropAt: -1, bumps: 0, bounceAt: -10, over: false, landed: null as null | { left: number; right: number } });
  const [, force] = useState(0);
  const s = g.current;

  const t = useGameLoop((time) => {
    if (s.over) return;
    if (s.dropAt >= 0 && time >= s.dropAt + BELT.fall) {
      const land = beltLanding(cartons, s.dropAt);
      if (land.ok) {
        s.landed = land;
        s.over = true;
        onDone(makeResult('conveyor', conveyorAccuracy({ left: land.left, right: land.right, bumps: s.bumps, seconds: s.dropAt }), s.bumps, s.dropAt, `간격 ${Math.round(land.left)} / ${Math.round(land.right)}px${s.bumps ? ` · 걸림 ${s.bumps}` : ''}`));
        return;
      }
      s.bumps += 1;
      s.bounceAt = time;
      s.dropAt = -1;
      if (s.bumps >= BELT.tries) {
        s.over = true;
        onDone(makeResult('conveyor', 0, s.bumps, time, '컨베이어 걸림 3회 · 수동 투입'));
      }
    }
    if (!s.over && time > BELT.limit && s.dropAt < 0) {
      s.over = true;
      onDone(makeResult('conveyor', 0, s.bumps, time, '시간 초과 · 수동 투입'));
    }
  }, !s.over);

  const drop = () => {
    if (s.over || s.dropAt >= 0 || t - s.bounceAt < 0.45) return;
    s.dropAt = t;
    force((n) => n + 1);
  };
  useSpace(drop, !s.over);

  useProbe(() => {
    if (s.over || s.dropAt >= 0 || t - s.bounceAt < 0.45) return { kind: 'conveyor', ready: false };
    const land = beltLanding(cartons, t);
    return { kind: 'conveyor', ready: land.ok && Math.min(land.left, land.right) >= 16 && Math.abs(land.left - land.right) < 40 };
  });

  const shift = BELT.speed * t;
  const falling = s.dropAt >= 0 ? Math.min(1, (t - s.dropAt) / BELT.fall) : s.landed ? 1 : 0;
  const bounce = t - s.bounceAt < 0.45 ? Math.sin(((t - s.bounceAt) / 0.45) * Math.PI) : 0;
  const boxX = s.landed ? BELT.dropX - BELT.boxW / 2 + BELT.speed * (t - s.dropAt - BELT.fall) : BELT.dropX - BELT.boxW / 2;
  const boxY = 26 + falling * (BELT_Y - 26 - 46) - bounce * 34;

  return (
    <div className="mg-belt">
      <div className="row between small">
        <span>
          남은 기회 <strong>{BELT.tries - s.bumps}</strong> / {BELT.tries}
        </span>
        <span className="muted">{spec.product.name} 박스</span>
      </div>
      <TimeBar left={BELT.limit - t} total={BELT.limit} />
      <svg className="mg-area" viewBox={`0 0 ${BELT.width} ${BELT_H}`} width={BELT.width} height={BELT_H} onMouseDown={(e) => e.button === 0 && drop()} data-mg-area="conveyor">
        <rect width={BELT.width} height={BELT_H} fill="#e8eef6" />
        {/* belt with rollers */}
        <rect x="0" y={BELT_Y} width={BELT.width} height="26" fill="#475569" />
        {Array.from({ length: 28 }, (_, i) => {
          const x = (((i * 22 + shift) % (BELT.width + 22)) + BELT.width + 22) % (BELT.width + 22) - 11;
          return <rect key={i} x={x} y={BELT_Y + 4} width="3" height="18" fill="#64748b" />;
        })}
        <rect x="0" y={BELT_Y + 26} width={BELT.width} height="8" fill="#ffcc00" />
        {/* drop guide */}
        <rect x={BELT.dropX - BELT.boxW / 2} y={BELT_Y - 4} width={BELT.boxW} height="4" fill="#ff8a1f" opacity="0.8" />
        {cartons.map((c, i) => {
          const x = c.x + shift;
          if (x > BELT.width + 10 || x + c.w < -10) return null;
          return (
            <g key={i} transform={`translate(${x} ${BELT_Y - 40})`}>
              <rect width={c.w} height="40" rx="3" fill="#c99b62" stroke="#9a6d3a" />
              <rect x={c.w / 2 - 6} width="12" height="40" fill="#e9d2a6" />
            </g>
          );
        })}
        {/* the player's box */}
        <g transform={`translate(${boxX} ${boxY})`} className={bounce > 0 ? 'mg-shake' : ''}>
          <rect width={BELT.boxW} height="46" rx="3" fill={spec.product.color} stroke="#0f172a" strokeOpacity="0.25" />
          <rect x={BELT.boxW / 2 - 7} width="14" height="46" fill="#fff" opacity="0.5" />
          <text x={BELT.boxW / 2} y="29" textAnchor="middle" className="mg-box-text">
            검수 완료
          </text>
        </g>
        {bounce > 0 && (
          <text x={BELT.dropX} y="20" textAnchor="middle" className="mg-warn-text">
            걸렸어요! 빈 공간에 다시
          </text>
        )}
      </svg>
      <div className="muted small">벨트 위 박스 사이 빈 공간이 주황색 표시 아래로 올 때 Space(또는 클릭)로 내려놓으세요.</div>
    </div>
  );
}

const SLOT_W = 460;
const SLOT_H = 220;

/**
 * Putaway: the carton sways in the arms in front of the rack bay (higher and heavier = faster).
 * Push it in (Space / click) when it is between the uprights; against an upright it bounces back.
 */
export function SlotGame({ spec, onDone }: GameProps<SlotSpec>) {
  const motion = useMemo(() => slotMotion(spec.level, spec.weightKg, spec.seed), [spec]);
  const g = useRef({ bumps: 0, bumpAt: -10, pushedAt: -1, offset: 0, over: false });
  const [, force] = useState(0);
  const s = g.current;
  const tol = (SLOT.bayW - SLOT.boxW) / 2;

  const t = useGameLoop((time) => {
    if (s.over) return;
    if (time > SLOT.limit) {
      s.over = true;
      onDone(makeResult('slot', 0, s.bumps, time, '시간 초과'));
    }
  }, !s.over);

  const push = () => {
    if (s.over || t - s.bumpAt < 0.4) return;
    const offset = motion(t);
    const check = slotCheck(offset);
    if (check.ok) {
      s.over = true;
      s.pushedAt = t;
      s.offset = offset;
      onDone(makeResult('slot', slotAccuracy({ precision: check.precision, bumps: s.bumps, seconds: t }), s.bumps, t, `중심에서 ${Math.round(Math.abs(offset))}px${s.bumps ? ` · 충돌 ${s.bumps}` : ''}`));
      force((n) => n + 1);
      return;
    }
    s.bumps += 1;
    s.bumpAt = t;
    if (s.bumps >= SLOT.tries) {
      s.over = true;
      onDone(makeResult('slot', 0, s.bumps, t, '랙 기둥 충돌 3회'));
    }
    force((n) => n + 1);
  };
  useSpace(push, !s.over);

  useProbe(() => ({ kind: 'slot', ready: !s.over && t - s.bumpAt >= 0.4 && Math.abs(motion(t)) <= tol * 0.45 }));

  const cx = SLOT_W / 2;
  const offset = s.pushedAt >= 0 ? s.offset : motion(t);
  const bump = t - s.bumpAt < 0.4 ? Math.sin(((t - s.bumpAt) / 0.4) * Math.PI) : 0;
  const pushed = s.pushedAt >= 0 ? Math.min(1, (t - s.pushedAt) / 0.3) : 0;
  const scale = 1 - pushed * 0.25 + bump * 0.04;
  const levelLabel = `${spec.level}층`;

  return (
    <div className="mg-slot">
      <div className="row between small">
        <span>
          {spec.location} · <strong>{levelLabel}</strong> · 박스 {spec.weightKg.toFixed(1)}kg
        </span>
        <span>
          남은 기회 <strong>{SLOT.tries - s.bumps}</strong> / {SLOT.tries}
        </span>
      </div>
      <TimeBar left={SLOT.limit - t} total={SLOT.limit} />
      <svg className="mg-area" viewBox={`0 0 ${SLOT_W} ${SLOT_H}`} width={SLOT_W} height={SLOT_H} onMouseDown={(e) => e.button === 0 && push()} data-mg-area="slot">
        <rect width={SLOT_W} height={SLOT_H} fill="#e8eef6" />
        {/* bay opening: beams and uprights */}
        <rect x={cx - SLOT.bayW / 2 - 16} y="20" width="16" height="190" fill="#2f6db5" />
        <rect x={cx + SLOT.bayW / 2} y="20" width="16" height="190" fill="#2f6db5" />
        {Array.from({ length: 9 }, (_, i) => (
          <g key={i}>
            <rect x={cx - SLOT.bayW / 2 - 11} y={28 + i * 20} width="6" height="8" fill="#e8eef6" />
            <rect x={cx + SLOT.bayW / 2 + 5} y={28 + i * 20} width="6" height="8" fill="#e8eef6" />
          </g>
        ))}
        <rect x={cx - SLOT.bayW / 2 - 16} y="40" width={SLOT.bayW + 32} height="12" fill="#ff8a1f" />
        <rect x={cx - SLOT.bayW / 2 - 16} y="178" width={SLOT.bayW + 32} height="12" fill="#ff8a1f" />
        <rect x={cx - SLOT.bayW / 2} y="52" width={SLOT.bayW} height="126" fill="#cbd5e1" opacity="0.55" />
        <text x={cx} y="34" textAnchor="middle" className="mg-loc-text">
          {spec.location}
        </text>
        {/* center guide */}
        <path d={`M${cx} 58 l-6 -8 h12 z`} fill="#16a34a" />
        <rect x={cx - tol} y="186" width={tol * 2} height="4" fill="#16a34a" opacity="0.7" />
        {/* the carton in the arms */}
        <g transform={`translate(${cx + offset} ${118}) scale(${scale})`} className={bump > 0 ? 'mg-shake' : ''}>
          <rect x={-SLOT.boxW / 2} y="-44" width={SLOT.boxW} height="88" rx="4" fill="#c99b62" stroke={bump > 0 ? '#dc2626' : '#9a6d3a'} strokeWidth={bump > 0 ? 3 : 1} />
          <rect x="-8" y="-44" width="16" height="88" fill="#e9d2a6" />
          <path d="M0 -10 v20 M-10 0 h20" stroke="#0f172a" strokeOpacity="0.35" strokeWidth="2" />
        </g>
        {bump > 0 && (
          <text x={cx} y="16" textAnchor="middle" className="mg-warn-text">
            쿵! 기둥에 부딪혔어요
          </text>
        )}
      </svg>
      <div className="muted small">흔들리는 박스가 두 기둥 사이(초록 표시)에 들어올 때 Space(또는 클릭)로 밀어 넣으세요. 가운데일수록 점수가 높아요.</div>
    </div>
  );
}
