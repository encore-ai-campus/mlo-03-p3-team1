import { useMemo, useRef, useState } from 'react';
import { COUNT, countAccuracy, countTokens, unitsPerToken } from '../../game/minigames/rules';
import { makeResult, type MiniGameSpec } from '../../game/minigames/types';
import { ProductBadge, TimeBar, useGameLoop, type GameProps } from './shared';

type CountSpec = Extract<MiniGameSpec, { kind: 'count' }>;

/**
 * Receiving inspection: count the units of the carton against the ASN quantity (click each one once)
 * and separate a unit of another SKU that the supplier packed by mistake (right click).
 */
export function CountGame({ spec, onDone }: GameProps<CountSpec>) {
  const tokens = useMemo(() => countTokens(spec.quantity, spec.odd !== null, spec.seed), [spec]);
  const per = unitsPerToken(spec.quantity);
  const good = tokens.filter((k) => !k.odd);
  const [counted, setCounted] = useState<number[]>([]);
  const [separated, setSeparated] = useState(false);
  const [flash, setFlash] = useState<{ id: number; text: string } | null>(null);
  const g = useRef({ doubles: 0, wrong: 0, over: false, started: -1 });
  const s = g.current;
  const units = counted.reduce((sum, id) => sum + (tokens[id]?.units ?? 0), 0);

  const finish = (t: number, ids: number[], sep: boolean, timedOut = false) => {
    if (s.over) return;
    s.over = true;
    const share = ids.length / good.length;
    const acc = countAccuracy({ seconds: t, tokens: tokens.length, doubles: s.doubles, wrongClicks: s.wrong, oddMissed: spec.odd !== null && !sep }) * (timedOut ? share : 1);
    const parts = [`${ids.reduce((sum, id) => sum + tokens[id].units, 0)}/${spec.quantity}개 확인`];
    if (spec.odd) parts.push(sep ? '혼입 분리' : '혼입 놓침');
    if (s.doubles) parts.push(`중복 ${s.doubles}`);
    if (s.wrong) parts.push(`오분류 ${s.wrong}`);
    onDone(makeResult('count', acc, s.doubles + s.wrong + (spec.odd && !sep ? 1 : 0), t, parts.join(' · ')));
  };

  const t = useGameLoop((time) => {
    if (!s.over && time > COUNT.limit) finish(time, counted, separated, true);
  }, !s.over);

  const say = (id: number, text: string) => {
    setFlash({ id, text });
    window.setTimeout(() => setFlash((f) => (f?.id === id ? null : f)), 700);
  };

  const done = (ids: number[], sep: boolean) => {
    if (ids.length === good.length && (spec.odd === null || sep)) finish(t, ids, sep);
  };

  const click = (id: number, right: boolean) => {
    if (s.over) return;
    const token = tokens[id];
    if (token.odd) {
      if (!right) {
        s.wrong += 1;
        say(id, '다른 상품이에요 · 우클릭으로 분리');
        return;
      }
      setSeparated(true);
      done(counted, true);
      return;
    }
    if (right) {
      s.wrong += 1;
      say(id, '주문 상품이에요 · 좌클릭으로 세기');
      return;
    }
    if (counted.includes(id)) {
      s.doubles += 1;
      say(id, '이미 센 상품 (중복)');
      return;
    }
    const ids = [...counted, id];
    setCounted(ids);
    done(ids, separated);
  };

  return (
    <div className="mg-count">
      <div className="row between small">
        <span>
          ASN 수량 <strong>{spec.quantity}개</strong> · 센 수량 <strong className={units === spec.quantity ? 'ok-text' : ''}>{units}개</strong>
          {per > 1 && <span className="muted"> (묶음 1개 = {per}개)</span>}
        </span>
        <span className="row gap">
          <ProductBadge card={spec.product} size={22} />
          <span className="muted">{spec.product.name}</span>
        </span>
      </div>
      <TimeBar left={COUNT.limit - t} total={COUNT.limit} />
      <div className="mg-area mg-count-area" style={{ width: COUNT.width, height: COUNT.height }} onContextMenu={(e) => e.preventDefault()} data-mg-area="count">
        {tokens.map((k) => {
          const isCounted = counted.includes(k.id);
          const card = k.odd && spec.odd ? spec.odd : spec.product;
          if (k.odd && separated) return null;
          return (
            <button
              key={k.id}
              type="button"
              className={`mg-token${isCounted ? ' counted' : ''}`}
              style={{ left: k.x - COUNT.token / 2, top: k.y - COUNT.token / 2, transform: `rotate(${k.rot}deg)` }}
              data-token={k.odd ? 'odd' : 'good'}
              data-counted={isCounted ? '1' : '0'}
              onMouseDown={(e) => {
                if (e.button === 0 || e.button === 2) click(k.id, e.button === 2);
              }}
              title={card.name}
            >
              <ProductBadge card={card} size={COUNT.token - 6} />
              {k.units > 1 && <span className="mg-token-units">×{k.units}</span>}
              {isCounted && <span className="mg-token-check">{counted.indexOf(k.id) + 1}</span>}
              {flash?.id === k.id && <span className="mg-token-flash">{flash.text}</span>}
            </button>
          );
        })}
        {spec.odd && (
          <div className={`mg-reject-tray${separated ? ' filled' : ''}`}>
            {separated ? <ProductBadge card={spec.odd} size={26} /> : null}
            <span>혼입 분리</span>
          </div>
        )}
      </div>
      <div className="muted small">좌클릭: 세기 · 우클릭: 다른 상품 분리. 같은 상품을 두 번 세면 감점이에요.</div>
    </div>
  );
}
