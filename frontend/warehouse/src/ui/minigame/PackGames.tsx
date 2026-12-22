import { useMemo, useRef, useState, type MouseEvent as ReactMouseEvent } from 'react';
import { bestBox, boxAccuracy, BOXES, judgeBox, packVolume, pickAccuracy, pickShelf, seamY, TAPE, tapeAccuracy, tapeProgress, tapeSeam, VOID_FILL, type Vec } from '../../game/minigames/rules';
import { makeResult, type MiniGameSpec } from '../../game/minigames/types';
import { areaMapper, ProductBadge, TimeBar, useGameLoop, useProbe, type GameProps } from './shared';

type PickSpec = Extract<MiniGameSpec, { kind: 'pick' }>;
type BoxSpec = Extract<MiniGameSpec, { kind: 'box' }>;
type TapeSpec = Extract<MiniGameSpec, { kind: 'tape' }>;

const PICK_LIMIT = 30;

/** Clicking a choice must not focus it: Space / Enter would press it again. */
const noFocus = (e: ReactMouseEvent) => e.preventDefault();

/**
 * Picking: the shelf holds look-alike products (same category, same colors). Pick the SKU of the pick
 * list, as many as asked; a wrong one is a mispick (put back, points lost).
 */
export function PickGame({ spec, onDone }: GameProps<PickSpec>) {
  const [line, setLine] = useState(0);
  const [picked, setPicked] = useState(0);
  const [wrong, setWrong] = useState<string | null>(null);
  const g = useRef({ mispicks: 0, over: false });
  const s = g.current;
  const want = spec.lines[Math.min(line, spec.lines.length - 1)];
  const shelf = useMemo(() => pickShelf(want, spec.pool, spec.seed + line * 31), [want, spec, line]);
  const units = spec.lines.reduce((sum, l) => sum + l.quantity, 0);

  const finish = (t: number, timedOut: boolean) => {
    if (s.over) return;
    s.over = true;
    const done = spec.lines.slice(0, line).reduce((sum, l) => sum + l.quantity, 0) + picked;
    const acc = pickAccuracy({ seconds: t, lines: spec.lines.length, units, mispicks: s.mispicks }) * (timedOut ? done / units : 1);
    onDone(makeResult('pick', acc, s.mispicks, t, `${units}개 피킹${s.mispicks ? ` · 오피킹 ${s.mispicks}` : ''}`));
  };

  const t = useGameLoop((time) => {
    if (!s.over && time > PICK_LIMIT) finish(time, true);
  }, !s.over);

  const click = (sku: string) => {
    if (s.over) return;
    if (sku !== want.sku) {
      s.mispicks += 1;
      setWrong(sku);
      window.setTimeout(() => setWrong((w) => (w === sku ? null : w)), 600);
      return;
    }
    const n = picked + 1;
    if (n < want.quantity) {
      setPicked(n);
      return;
    }
    if (line + 1 < spec.lines.length) {
      setLine(line + 1);
      setPicked(0);
      return;
    }
    setPicked(n);
    finish(t, false);
  };

  return (
    <div className="mg-pick">
      <div className="mg-pick-order" data-want-sku={want.sku}>
        <ProductBadge card={want} size={34} />
        <div>
          <div className="small muted">
            피킹 지시 {Math.min(line + 1, spec.lines.length)} / {spec.lines.length} · {want.location}
          </div>
          <strong>{want.name}</strong> <span className="muted small">{want.sku}</span>
        </div>
        <div className="mg-pick-qty">
          {picked} / {want.quantity}
        </div>
      </div>
      <TimeBar left={PICK_LIMIT - t} total={PICK_LIMIT} />
      <div className="mg-shelf" data-mg-area="pick">
        {shelf.map((card) => (
          <button key={card.sku} type="button" className={`mg-shelf-item${wrong === card.sku ? ' wrong' : ''}`} data-sku={card.sku} onMouseDown={noFocus} onClick={() => click(card.sku)}>
            <ProductBadge card={card} size={38} />
            <span className="mg-shelf-name">{card.name}</span>
            <span className="mg-shelf-sku">{card.sku}</span>
            {wrong === card.sku && <span className="mg-token-flash">오피킹! 되돌려 놨어요</span>}
          </button>
        ))}
      </div>
      <div className="muted small">비슷한 상품이 섞여 있어요. 상품명과 SKU를 확인하고 지시 수량만큼 클릭하세요.</div>
    </div>
  );
}

/**
 * Packing: choose the smallest box that holds the order with its void fill. Too small does not close
 * (choose again); too big wastes material and shipping space.
 */
export function BoxGame({ spec, onDone }: GameProps<BoxSpec>) {
  const [tried, setTried] = useState<number[]>([]);
  const g = useRef({ over: false, tooSmall: 0 });
  const s = g.current;
  const t = useGameLoop(() => undefined, !s.over);
  const best = bestBox(spec.items);

  const choose = (i: number) => {
    if (s.over) return;
    const j = judgeBox(i, spec.items);
    if (!j.fits) {
      s.tooSmall += 1;
      setTried((x) => [...x, i]);
      return;
    }
    s.over = true;
    setTried((x) => [...x, i]);
    const note = j.extra ? `${BOXES[i].id} 선택 · 최적은 ${BOXES[best].id}` : `최적 박스 ${BOXES[i].id}`;
    onDone(makeResult('box', boxAccuracy({ extra: j.extra, tooSmall: s.tooSmall, seconds: t }), s.tooSmall + j.extra, t, note));
  };

  return (
    <div className="mg-box">
      <table className="mg-items">
        <thead>
          <tr>
            <th>상품</th>
            <th>개당 부피</th>
            <th>수량</th>
          </tr>
        </thead>
        <tbody>
          {spec.items.map((item) => (
            <tr key={item.sku}>
              <td>
                <span className="row gap">
                  <ProductBadge card={item} size={22} />
                  {item.name}
                </span>
              </td>
              <td>{item.volumeL.toFixed(2)} L</td>
              <td>× {item.quantity}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="muted small">필요한 부피 = 개당 부피 × 수량의 합 + 완충재 {Math.round((VOID_FILL - 1) * 100)}%</div>
      <div className="mg-boxes" data-mg-area="box">
        {BOXES.map((b, i) => {
          const failed = tried.includes(i) && i < best;
          return (
            <button key={b.id} type="button" className={`mg-box-option${failed ? ' failed' : ''}`} data-box={b.id} data-capacity={b.capacityL} onMouseDown={noFocus} onClick={() => choose(i)} disabled={failed}>
              <span className="mg-box-shape" style={{ width: 26 + i * 12, height: 18 + i * 8 }} />
              <strong>{b.id}</strong>
              <span className="small muted">
                {b.name} · {b.capacityL} L
              </span>
              {failed && <span className="mg-token-flash">안 닫혀요!</span>}
            </button>
          );
        })}
      </div>
      {s.over && <div className="small">상품 + 완충재 {packVolume(spec.items).toFixed(2)} L</div>}
    </div>
  );
}

/**
 * Sealing: drag the tape along the seam of the flaps in one straight stroke (several strokes are
 * allowed, but cost points). The waybill is attached once the box is sealed.
 */
export function TapeGame({ spec, onDone }: GameProps<TapeSpec>) {
  const area = useRef<SVGSVGElement>(null);
  const map = areaMapper(area, TAPE.width, TAPE.height);
  const seam = useMemo(() => tapeSeam(spec.seed), [spec]);
  const g = useRef({ drawing: false, started: -1, over: false, strips: [] as Vec[][] });
  const [, force] = useState(0);
  const s = g.current;
  const strips = s.strips;
  const progress = tapeProgress(strips, seam);

  const finish = (t: number, all: Vec[][]) => {
    if (s.over) return;
    s.over = true;
    const p = tapeProgress(all, seam);
    const seconds = s.started >= 0 ? t - s.started : t;
    onDone(makeResult('tape', tapeAccuracy({ coverage: p.coverage, deviation: p.deviation, seconds, strips: all.length }), Math.max(0, all.length - 1), seconds, `덮은 비율 ${Math.round(p.coverage * 100)}% · 오차 ${p.deviation.toFixed(1)}px`));
  };

  const t = useGameLoop((time) => {
    if (!s.over && time > TAPE.limit) finish(time, s.strips);
  }, !s.over);

  const point = (e: ReactMouseEvent) => map.toArea(e.clientX, e.clientY);

  const down = (e: ReactMouseEvent) => {
    if (s.over || e.button !== 0) return;
    s.drawing = true;
    if (s.started < 0) s.started = t;
    s.strips = [...s.strips, [point(e)]];
    force((n) => n + 1);
  };
  const move = (e: ReactMouseEvent) => {
    if (!s.drawing || s.over) return;
    s.strips[s.strips.length - 1].push(point(e));
    force((n) => n + 1);
  };
  const up = () => {
    if (!s.drawing) return;
    s.drawing = false;
    // Sealed once the seam is covered (a little margin at the ends is fine).
    if (tapeProgress(s.strips, seam).coverage >= 0.95) finish(t, s.strips);
    force((n) => n + 1);
  };

  useProbe(() => (s.over ? null : { kind: 'tape', from: map.toClient(seam.a.x - 6, seam.a.y), to: map.toClient(seam.b.x + 6, seam.b.y) }));

  const flapTop = `M${TAPE.x1 - 30} 30 H${TAPE.x2 + 30} V${seamY(seam, TAPE.x2 + 30)} L${TAPE.x1 - 30} ${seamY(seam, TAPE.x1 - 30)} Z`;
  const flapBottom = `M${TAPE.x1 - 30} ${TAPE.height - 30} H${TAPE.x2 + 30} V${seamY(seam, TAPE.x2 + 30)} L${TAPE.x1 - 30} ${seamY(seam, TAPE.x1 - 30)} Z`;

  return (
    <div className="mg-tape">
      <div className="row between small">
        <span>
          {spec.orderNumber} · 덮은 비율 <strong>{Math.round(progress.coverage * 100)}%</strong>
        </span>
        <span className="muted">테이프 {strips.length}줄</span>
      </div>
      <TimeBar left={TAPE.limit - t} total={TAPE.limit} />
      <svg
        ref={area}
        className="mg-area mg-tape-area"
        viewBox={`0 0 ${TAPE.width} ${TAPE.height}`}
        width={TAPE.width}
        height={TAPE.height}
        onMouseDown={down}
        onMouseMove={move}
        onMouseUp={up}
        onMouseLeave={up}
        data-mg-area="tape"
      >
        <rect width={TAPE.width} height={TAPE.height} fill="#e8eef6" />
        <path d={flapTop} fill="#d2a46b" stroke="#9a6d3a" />
        <path d={flapBottom} fill="#c99b62" stroke="#9a6d3a" />
        <line x1={seam.a.x - 30} y1={seamY(seam, seam.a.x - 30)} x2={seam.b.x + 30} y2={seamY(seam, seam.b.x + 30)} stroke="#7c5a2e" strokeWidth="2" strokeDasharray="6 4" />
        <path d={`M${seam.a.x - 22} ${seam.a.y - 9} l14 9 l-14 9 z`} fill="#16a34a" />
        <circle cx={seam.b.x + 10} cy={seam.b.y} r="5" fill="none" stroke="#16a34a" strokeWidth="2" />
        {strips.map((strip, i) => (
          <polyline key={i} points={strip.map((p) => `${p.x},${p.y}`).join(' ')} className="mg-tape-strip" />
        ))}
      </svg>
      <div className="muted small">▶에서 마우스를 누른 채 점선을 따라 ○까지 한 번에 드래그하세요.</div>
    </div>
  );
}
