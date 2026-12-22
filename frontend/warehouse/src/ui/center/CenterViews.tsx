import { useState, type FormEvent } from 'react';
import { useStore } from 'zustand';
import { getCenter, getLiveStock, resetNetwork } from '../../center';
import { truckOf, type CenterOperations } from '../../center/CenterOperations';
import { CENTERS, placeName } from '../../center/centers';
import { BOX_UNITS, type Transfer } from '../../center/link';
import type { LiveStock } from '../../center/liveStock';
import { config } from '../../config';
import { localWms } from '../../mock/localWms';
import { useGameStore } from '../../state/gameStore';
import { SyncNote, UnconfirmedNote, UnconfirmedRequests } from './StockViews';

const MAX_BOXES = 12;

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;

interface Row {
  id: string;
  outbound: boolean;
  place: string;
  dock: string | null;
  done: number;
  total: number;
  state: string;
}

/** One transfer as seen from this center. */
function describe(t: Transfer, centerId: string): Row {
  const now = Date.now() / 1000;
  const outbound = t.from === centerId;
  const truck = truckOf(t, centerId, now);
  const done = t.boxes.filter((b) => (outbound ? b.loaded : b.unloaded)).length;
  let state: string;
  if (t.status === 'COMPLETED') state = '완료';
  else if (t.status === 'IN_TRANSIT') state = `운송 중 · ${clock(Math.max(0, (t.arrivesAt ?? now) - now))} 후 도착`;
  else if (outbound && t.status === 'ARRIVED') state = '도착 · 상대 센터 하차 대기';
  else if (truck?.phase === 'arriving') state = '트럭 진입 중';
  else if (truck?.phase === 'docked') state = outbound ? '상차 중' : '하차 중';
  else state = '도크 대기';
  return { id: t.id, outbound, place: placeName(outbound ? t.to : t.from), dock: truck?.dock ?? null, done, total: t.boxes.length, state };
}

/** HUD card: the center, its trucks and how far they are loaded / unloaded. */
export function CenterCard() {
  const ops = getCenter();
  return ops ? <Card ops={ops} /> : null;
}

function Card({ ops }: { ops: CenterOperations }) {
  const transfers = useStore(ops.store, (s) => s.transfers);
  const open = transfers.filter((t) => t.status !== 'COMPLETED');
  return (
    <div className="panel panel-dark tasks-card center-card">
      <div className="row between">
        <strong>🏭 {ops.center.name}</strong>
        <span className="badge badge-live">{ops.center.id}</span>
      </div>
      <SyncNote />
      <UnconfirmedNote />
      {open.length === 0 && <div className="small muted">오가는 트럭이 없어요. F › 입고·출고에서 등록하세요.</div>}
      {open.slice(0, 5).map((t) => {
        const r = describe(t, ops.center.id);
        return (
          <div key={r.id} className="center-row">
            <div className="row between">
              <span>
                {r.outbound ? '📤' : '📥'} {r.place}
                {r.outbound ? '행' : '에서'}
              </span>
              <strong>
                {r.done}/{r.total} 박스
              </strong>
            </div>
            <div className="small muted">
              {r.dock ? `${r.dock} · ` : ''}
              {r.state}
            </div>
          </div>
        );
      })}
      {open.length > 5 && <div className="small muted">외 {open.length - 5}건</div>}
    </div>
  );
}

/** PDA tab: registers receipts and transfers in the stock ledger. */
export function TransferDesk() {
  const ops = getCenter();
  const live = getLiveStock();
  return ops && live ? <Desk ops={ops} live={live} /> : null;
}

function Desk({ ops, live }: { ops: CenterOperations; live: LiveStock }) {
  const transfers = useStore(ops.store, (s) => s.transfers);
  const products = useStore(localWms, (s) => s.products);
  const busy = useStore(live.store, (s) => s.busy);
  useStore(localWms, (s) => s.inventoryVersion); // the available boxes follow the stock
  const others = CENTERS.filter((c) => c.id !== ops.center.id);
  const [outbound, setOutbound] = useState(false);
  const [to, setTo] = useState(others[0].id);
  const [sku, setSku] = useState(Object.keys(products)[0] ?? '');
  const [boxes, setBoxes] = useState(2);
  const [refusal, setRefusal] = useState<string | null>(null);
  const available = ops.availableBoxes(sku);
  const limit = outbound ? Math.min(MAX_BOXES, available) : MAX_BOXES;
  const valid = Number.isInteger(boxes) && boxes >= 1 && boxes <= limit;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!valid || busy) return;
    const toast = useGameStore.getState().toast;
    const line = { sku, boxes };
    const result = outbound ? await live.requestOutbound(ops, to, line) : await live.requestInbound(ops, line);
    // An unconfirmed one is shown from the store: it must outlive this form.
    setRefusal('refusal' in result && !result.unconfirmed ? result.refusal : null);
    if ('refusal' in result) return;
    toast(`${result.transfer.id} ${outbound ? `출고 등록 · ${placeName(to)}행 ${boxes}박스` : `입고 등록 · ${boxes}박스가 곧 도착해요.`}`, 'success');
  };

  return (
    <div className="pda-section">
      <div className="pda-note">등록하면 <b>실제 재고</b>에 바로 반영되고 쇼핑몰 주문 가능 수량도 바뀌어요. 1박스는 {BOX_UNITS}개예요. 목록에 없는 상품은 ‘센터 재고’에서 먼저 랙에 진열하세요.</div>
      <UnconfirmedRequests live={live} />
      <form className="pda-card transfer-form" onSubmit={submit}>
        <div className="kind-buttons" role="group" aria-label="구분">
          <button type="button" className={outbound ? '' : 'on'} aria-pressed={!outbound} onClick={() => setOutbound(false)}>
            📥 입고
          </button>
          <button type="button" className={outbound ? 'on' : ''} aria-pressed={outbound} onClick={() => setOutbound(true)}>
            📤 출고
          </button>
        </div>
        <div className="small muted">{outbound ? `${ops.center.name} → 다른 센터` : `공급처 → ${ops.center.name}`}</div>
        {outbound && (
          <label>
            도착 센터
            <select className="pda-input" name="to" value={to} onChange={(e) => setTo(e.target.value)}>
              {others.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
        )}
        <label>
          상품
          <select className="pda-input" name="sku" value={sku} onChange={(e) => setSku(e.target.value)}>
            {Object.values(products).map((p) => (
              <option key={p.sku} value={p.sku}>
                {p.name} ({p.sku})
              </option>
            ))}
          </select>
        </label>
        <label>
          <span>
            박스 수 {outbound && <span className="muted">· 보낼 수 있는 재고 {available}박스</span>}
          </span>
          <input className="pda-input" name="boxes" type="number" min={1} max={Math.max(1, limit)} value={boxes || ''} onChange={(e) => setBoxes(Number(e.target.value))} />
        </label>
        <button className="pda-button" type="submit" disabled={!valid || busy}>
          {busy ? '재고 반영 중…' : outbound ? '출고 등록' : '입고 등록'}
        </button>
        {refusal && (
          <div className="small warn-text" role="alert">
            {refusal}
          </div>
        )}
      </form>
      {[...transfers]
        .reverse()
        .slice(0, 12)
        .map((t) => {
          const r = describe(t, ops.center.id);
          return (
            <div key={r.id} className="pda-card">
              <div className="row between">
                <strong>
                  {r.id} · {r.outbound ? `${r.place}행` : `${r.place}에서`}
                </strong>
                <span className={t.status === 'COMPLETED' ? 'pill pill-ok' : 'pill'}>{r.state}</span>
              </div>
              <div className="small muted">
                {r.dock ? `도크 ${r.dock} · ` : ''}
                {r.outbound ? '상차' : '하차'} {r.done}/{r.total}박스 · {[...new Set(t.boxes.map((b) => products[b.sku]?.name ?? b.sku))].join(', ')}
              </div>
            </div>
          );
        })}
      <button className="pda-button danger" onClick={() => window.confirm('모든 센터의 트럭과 진행 중인 작업을 지울까요? 이미 등록한 실제 재고는 되돌아가지 않아요. 다른 센터 탭은 먼저 닫아 주세요.') && resetNetwork()}>
        트럭·작업 내역 지우기
      </button>
    </div>
  );
}

/** Start screen: choose free play or the center this tab runs. */
export function CenterPicker() {
  const link = (id: string | null) => {
    const params = new URLSearchParams(window.location.search);
    if (id) params.set('center', id);
    else params.delete('center');
    const query = params.toString();
    return query ? `?${query}` : window.location.pathname;
  };
  return (
    <nav className="center-picker" aria-label="운영할 센터">
      <a className={config.center ? '' : 'on'} href={link(null)}>
        자유 플레이
      </a>
      {CENTERS.map((c) => (
        <a key={c.id} className={config.center?.id === c.id ? 'on' : ''} href={link(c.id)}>
          {c.name.replace(' 중앙센터', '')}
        </a>
      ))}
    </nav>
  );
}
