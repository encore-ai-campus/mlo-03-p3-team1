import { useMemo, useRef, useState } from 'react';
import { barcodeAligned, labelPath, qrAligned, scanAccuracy, SCAN, tremor, type Vec } from '../../game/minigames/rules';
import { rng } from '../../game/minigames/rng';
import { makeResult, type MiniGameSpec } from '../../game/minigames/types';
import { areaMapper, TimeBar, useGameLoop, useProbe, useSpaceHold, type GameProps } from './shared';

type ScanSpec = Extract<MiniGameSpec, { kind: 'scan' }>;

/** EAN-style bars for a code: [x, width] pairs inside `width` px. */
function bars(code: string, width: number): [number, number][] {
  const r = rng([...code].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7));
  const out: [number, number][] = [];
  let x = 0;
  while (x < width) {
    const w = 1 + Math.floor(r() * 3.2);
    if (x + w > width) break;
    if (out.length % 2 === 0 || r() < 0.5) out.push([x, w]);
    x += w + 1 + Math.floor(r() * 2.5);
  }
  return out;
}

/** QR-like modules (21 × 21) with the three finder squares. */
function qrModules(code: string): boolean[][] {
  const r = rng([...code].reduce((h, c) => (h * 131 + c.charCodeAt(0)) >>> 0, 3));
  const n = 21;
  const finder = (x: number, y: number) => {
    for (const [fx, fy] of [
      [0, 0],
      [n - 7, 0],
      [0, n - 7],
    ]) {
      const dx = x - fx;
      const dy = y - fy;
      if (dx >= 0 && dx < 7 && dy >= 0 && dy < 7) {
        const ring = Math.max(Math.abs(dx - 3), Math.abs(dy - 3));
        return ring === 3 || ring <= 1 ? 1 : 0;
      }
      if (dx >= -1 && dx <= 7 && dy >= -1 && dy <= 7) return 0;
    }
    return -1;
  };
  return Array.from({ length: n }, (_, y) =>
    Array.from({ length: n }, (_, x) => {
      const f = finder(x, y);
      return f === -1 ? r() < 0.48 : f === 1;
    }),
  );
}

/**
 * Scanning: aim the handheld scanner at the label (it sways a little, the hand trembles) and hold the
 * trigger (mouse button or Space) until it beeps. Barcodes need the laser line across all bars; a QR
 * code must be entirely inside the scanner frame.
 */
export function ScanGame({ spec, onDone }: GameProps<ScanSpec>) {
  const area = useRef<SVGSVGElement>(null);
  const map = areaMapper(area, SCAN.width, SCAN.height);
  const qr = spec.variant === 'qr';
  const paths = useMemo(() => spec.labels.map((_, i) => labelPath(spec.seed + i * 17)), [spec]);
  const shakes = useMemo(() => spec.labels.map((_, i) => tremor(spec.seed + i * 17)), [spec]);
  const codes = useMemo(() => spec.labels.map((l) => (qr ? { qr: qrModules(l.code), bars: [] } : { qr: [], bars: bars(l.code, SCAN.barcodeW) })), [spec, qr]);

  const g = useRef({ index: 0, labelStart: 0, hold: 0, trigger: false, pressRead: false, times: [] as (number | null)[], misses: 0, mouse: { x: SCAN.width / 2, y: SCAN.height - 40 } as Vec, beep: -1, over: false });
  const [, force] = useState(0);
  const s = g.current;

  const finish = (t: number) => {
    s.over = true;
    const ok = s.times.filter((x) => x !== null).length;
    onDone(makeResult('scan', scanAccuracy(s.times, s.misses), s.misses, t, `${ok}/${spec.labels.length} 스캔${s.misses ? ` · 헛스캔 ${s.misses}` : ''}`));
  };

  const next = (t: number, time: number | null) => {
    s.times.push(time);
    s.index += 1;
    s.labelStart = t;
    s.hold = 0;
    s.beep = t;
    if (s.index >= spec.labels.length) finish(t);
  };

  const t = useGameLoop((time, dt) => {
    if (s.over) return;
    const label = paths[s.index](time);
    const shake = shakes[s.index](time);
    const aim = { x: s.mouse.x + shake.x, y: s.mouse.y + shake.y };
    const aligned = qr ? qrAligned(aim, label) : barcodeAligned(aim, label);
    if (s.trigger && aligned) {
      s.pressRead = true;
      s.hold += dt;
      if (s.hold >= SCAN.hold) next(time, time - s.labelStart);
    } else {
      s.hold = Math.max(0, s.hold - 2 * dt);
    }
    if (!s.over && time - s.labelStart > SCAN.limit) next(time, null);
  }, !s.over);

  useSpaceHold((down) => press(down), !s.over);

  const press = (down: boolean) => {
    if (s.over) return;
    if (down && !s.trigger) {
      s.trigger = true;
      s.pressRead = false;
    } else if (!down && s.trigger) {
      s.trigger = false;
      if (!s.pressRead) s.misses += 1;
    }
    force((n) => n + 1);
  };

  useProbe(() => {
    if (s.over) return null;
    const label = paths[s.index](t);
    const shake = shakes[s.index](t);
    // Where the mouse must be for the scanner to point at the label's center right now.
    return { kind: 'scan', index: s.index, target: map.toClient(label.x - shake.x, label.y - shake.y), hold: s.hold };
  });

  const index = Math.min(s.index, spec.labels.length - 1);
  const label = paths[index](t);
  const shake = shakes[index](t);
  const aim = { x: s.mouse.x + shake.x, y: s.mouse.y + shake.y };
  const aligned = !s.over && (qr ? qrAligned(aim, label) : barcodeAligned(aim, label));
  const reading = s.trigger && aligned;
  const L = spec.labels[index];
  const cardW = qr ? 200 : 210;
  const cardH = qr ? 150 : 140;
  const beeping = t - s.beep < 0.35;

  return (
    <div className="mg-scan">
      <div className="row between small">
        <span>
          라벨 {Math.min(s.index + 1, spec.labels.length)} / {spec.labels.length}
          {s.misses > 0 && <span className="warn-text"> · 헛스캔 {s.misses}</span>}
        </span>
        <span className="muted">{qr ? '송장 QR이 스캐너 사각 프레임 안에 다 들어오게' : '빨간 레이저가 바코드 줄 전체를 가로지르게'}</span>
      </div>
      <TimeBar left={SCAN.limit - (t - s.labelStart)} total={SCAN.limit} />
      <svg
        ref={area}
        className={`mg-area mg-scan-area${beeping ? ' beep' : ''}`}
        viewBox={`0 0 ${SCAN.width} ${SCAN.height}`}
        width={SCAN.width}
        height={SCAN.height}
        onMouseMove={(e) => (s.mouse = map.toArea(e.clientX, e.clientY))}
        onMouseDown={(e) => e.button === 0 && press(true)}
        onMouseUp={(e) => e.button === 0 && press(false)}
        onMouseLeave={() => press(false)}
        data-mg-area="scan"
      >
        <defs>
          <pattern id="mg-cardboard" width="14" height="14" patternUnits="userSpaceOnUse">
            <rect width="14" height="14" fill="#c99b62" />
            <path d="M0 7h14" stroke="#b98a52" strokeWidth="1" />
          </pattern>
        </defs>
        <rect width={SCAN.width} height={SCAN.height} fill="url(#mg-cardboard)" />
        {!s.over && (
          <g transform={`translate(${label.x} ${label.y})`}>
            <rect x={-cardW / 2} y={-cardH / 2 - 16} width={cardW} height={cardH} rx="6" fill="#fff" stroke="#e2e8f0" />
            <text x={-cardW / 2 + 10} y={-cardH / 2 + 2} className="mg-label-title">
              {L.title}
            </text>
            {L.lines.map((line, i) => (
              <text key={line} x={-cardW / 2 + 10} y={-cardH / 2 + 16 + i * 12} className="mg-label-line">
                {line}
              </text>
            ))}
            {qr ? (
              <g transform={`translate(${-SCAN.qrSize / 2} ${-SCAN.qrSize / 2})`}>
                {codes[index].qr.flatMap((row, y) =>
                  row.map((on, x) => (on ? <rect key={`${x}-${y}`} x={(x * SCAN.qrSize) / 21} y={(y * SCAN.qrSize) / 21} width={SCAN.qrSize / 21 + 0.3} height={SCAN.qrSize / 21 + 0.3} fill="#0f172a" /> : null)),
                )}
              </g>
            ) : (
              <g transform={`translate(${-SCAN.barcodeW / 2} ${-SCAN.barcodeH / 2})`}>
                {codes[index].bars.map(([x, w]) => (
                  <rect key={x} x={x} y={0} width={w} height={SCAN.barcodeH} fill="#0f172a" />
                ))}
              </g>
            )}
            <text x={0} y={(qr ? SCAN.qrSize : SCAN.barcodeH) / 2 + 13} textAnchor="middle" className="mg-label-code">
              {L.code}
            </text>
          </g>
        )}
        {/* the scanner's aim: a laser line (barcode) or a square frame (QR) */}
        {qr ? (
          <g transform={`translate(${aim.x} ${aim.y})`} className={reading ? 'mg-aim reading' : aligned ? 'mg-aim aligned' : 'mg-aim'}>
            {[
              [-1, -1],
              [1, -1],
              [-1, 1],
              [1, 1],
            ].map(([sx, sy]) => (
              <path key={`${sx}${sy}`} d={`M${sx * SCAN.frameHalf} ${sy * (SCAN.frameHalf - 14)} V${sy * SCAN.frameHalf} H${sx * (SCAN.frameHalf - 14)}`} />
            ))}
            <circle r="2.5" />
          </g>
        ) : (
          <g className={reading ? 'mg-aim reading' : aligned ? 'mg-aim aligned' : 'mg-aim'}>
            <line x1={aim.x - SCAN.laserHalf} x2={aim.x + SCAN.laserHalf} y1={aim.y} y2={aim.y} className="mg-laser" />
            <circle cx={aim.x} cy={aim.y} r="3" />
          </g>
        )}
        {s.trigger && (
          <rect x="8" y={SCAN.height - 18} width={Math.min(1, s.hold / SCAN.hold) * 120} height="8" rx="4" className="mg-hold" />
        )}
      </svg>
      <div className="muted small">마우스를 누르고 있거나 Space를 누르고 있으면 스캔해요. 빗나간 채 누르면 헛스캔이에요.</div>
    </div>
  );
}
