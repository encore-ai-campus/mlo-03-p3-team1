import { useEffect, useMemo, useState } from 'react';
import { useStore } from 'zustand';
import { getLiveStock } from '../../center';
import { placeName } from '../../center/centers';
import { BOX_UNITS } from '../../center/link';
import type { LiveStock } from '../../center/liveStock';
import { localWms } from '../../mock/localWms';
import { useGameStore } from '../../state/gameStore';

const MAX_ROWS = 40;
const count = (n: number) => n.toLocaleString('ko-KR');
const clockTime = (seconds: number | null) => (seconds ? new Date(seconds * 1000).toLocaleTimeString('ko-KR') : '-');

/** How fresh the stock on screen is. */
export function SyncNote() {
  const live = getLiveStock();
  return live ? <Sync live={live} /> : null;
}

function Sync({ live }: { live: LiveStock }) {
  const syncedAt = useStore(live.store, (s) => s.stockSyncedAt);
  const error = useStore(live.store, (s) => s.stockError);
  return <Freshness label="재고" fresh="실제 재고" syncedAt={syncedAt} error={error} />;
}

function Freshness({ label, fresh, syncedAt, error }: { label: string; fresh: string; syncedAt: number | null; error: string | null }) {
  return error ? (
    <div className="small warn-text" role="status">
      ⚠ {label} 갱신 실패: {error} ({clockTime(syncedAt)} 기준)
    </div>
  ) : (
    <div className="small muted">
      {fresh} · {clockTime(syncedAt)} 기준
    </div>
  );
}

/** HUD line: stays while a request waits to be checked, also with the PDA closed. */
export function UnconfirmedNote() {
  const live = getLiveStock();
  return live ? <UnconfirmedCount live={live} /> : null;
}

function UnconfirmedCount({ live }: { live: LiveStock }) {
  const waiting = useStore(live.store, (s) => s.unconfirmed.length);
  return waiting ? (
    <div className="small warn-text" role="alert">
      ⚠ 확인이 필요한 등록 {waiting}건 · F › 입출고 이력
    </div>
  ) : null;
}

/** Requests to check before registering again. They are confirmed next to the movements (`confirmable`). */
export function UnconfirmedRequests({ live, confirmable = false }: { live: LiveStock; confirmable?: boolean }) {
  const requests = useStore(live.store, (s) => s.unconfirmed);
  const setTab = useGameStore((s) => s.setPdaTab);
  return requests.map((r) => (
    <div key={r.id} className="pda-card" role="alert">
      <strong>
        ⚠ {r.to ? `출고 · ${placeName(r.to)}행` : '입고'} · {r.name} {r.line.boxes}박스({count(r.line.boxes * BOX_UNITS)}개)
      </strong>
      <div className="small warn-text">
        {new Date(r.at * 1000).toLocaleString('ko-KR')} 등록 · {r.message}
      </div>
      {confirmable ? (
        <button className="pda-button" disabled={!r.checkable} onClick={() => live.confirmChecked(r.id)}>
          {r.checkable ? '아래 이력에서 확인했어요' : '이력을 새로고침해야 확인할 수 있어요'}
        </button>
      ) : (
        <button className="pda-button" onClick={() => setTab('movements')}>
          입출고 이력 확인하기
        </button>
      )}
    </div>
  ));
}

/** PDA tab: the whole ledger stock of the center, on the racks or not. */
export function CenterStock() {
  const live = getLiveStock();
  return live ? <Stock live={live} /> : null;
}

function Stock({ live }: { live: LiveStock }) {
  const items = useStore(live.store, (s) => s.items);
  const catalog = useStore(live.store, (s) => s.catalog);
  const catalogStatus = useStore(live.store, (s) => s.catalogStatus);
  const products = useStore(localWms, (s) => s.products);
  const inventory = useStore(localWms, (s) => s.inventory);
  const [query, setQuery] = useState('');
  const onRacks = useMemo(() => {
    const units: Record<string, number> = {};
    for (const r of Object.values(inventory)) units[r.sku] = (units[r.sku] ?? 0) + r.quantity;
    return units;
  }, [inventory]);
  const all = useMemo(() => {
    const held = Object.values(items);
    const none = Object.values(catalog).filter((c) => !items[c.sku]).map((c) => ({ sku: c.sku, name: c.name, brand: c.brand, quantity: 0 }));
    return [...held, ...none].sort((a, b) => b.quantity - a.quantity);
  }, [items, catalog]);
  const units = useMemo(() => Object.values(items).reduce((s, i) => s + i.quantity, 0), [items]);
  const q = query.trim().toLowerCase();
  const found = q ? all.filter((i) => i.sku === q || i.name.toLowerCase().includes(q) || i.brand.toLowerCase().includes(q)) : all;
  return (
    <div className="pda-section">
      <div className="pda-card">
        <strong>
          {count(Object.values(items).filter((i) => i.quantity > 0).length)}종 · {count(units)}개
        </strong>
        <SyncNote />
      </div>
      <input className="pda-input" type="search" aria-label="센터 재고 검색" placeholder="상품명·브랜드·상품 ID" value={query} onChange={(e) => setQuery(e.target.value)} />
      {catalogStatus === 'loading' && (
        <div className="muted small" role="status">
          전체 상품 목록을 불러오는 중이에요. 지금은 보유 상품만 검색돼요.
        </div>
      )}
      {catalogStatus === 'failed' && (
        <div className="pda-card" role="alert">
          <div className="small warn-text">⚠ 전체 상품 목록을 불러오지 못했어요. 지금은 보유 상품만 검색돼요.</div>
          <button className="pda-button" onClick={() => void live.loadCatalog()}>
            전체 상품 다시 불러오기
          </button>
        </div>
      )}
      {found.length === 0 && <div className="muted small">{catalogStatus === 'ready' ? '일치하는 상품이 없어요.' : '보유 상품 중에는 일치하는 상품이 없어요.'}</div>}
      {found.slice(0, MAX_ROWS).map((i) => (
        <div key={i.sku} className="pda-card">
          <div className="row between">
            <span>
              {i.name}{' '}
              <span className="muted small">
                {i.brand} · {i.sku}
              </span>
            </span>
            <strong className="nowrap">{count(i.quantity)}개</strong>
          </div>
          {products[i.sku] ? (
            <span className="pill pill-ok stock-show">랙 진열 중 · {count(onRacks[i.sku] ?? 0)}개</span>
          ) : (
            <button className="pda-button stock-show" onClick={() => live.show(i.sku)}>
              랙에 진열
            </button>
          )}
        </div>
      ))}
      {found.length > MAX_ROWS && <div className="muted small">{count(found.length - MAX_ROWS)}종이 더 있어요. 검색으로 좁혀 보세요.</div>}
    </div>
  );
}

/** PDA tab: latest ledger movements of the center (receipts, transfers, orders, adjustments). */
export function MovementLog() {
  const live = getLiveStock();
  return live ? <Movements live={live} /> : null;
}

function Movements({ live }: { live: LiveStock }) {
  const movements = useStore(live.store, (s) => s.movements);
  const syncedAt = useStore(live.store, (s) => s.movementsSyncedAt);
  const error = useStore(live.store, (s) => s.movementError);
  useEffect(() => void live.loadMovements(), [live]);
  return (
    <div className="pda-section">
      <button className="pda-button" onClick={() => void live.loadMovements()}>
        새로고침
      </button>
      <Freshness label="이력" fresh="입출고 이력" syncedAt={syncedAt} error={error} />
      <UnconfirmedRequests live={live} confirmable />
      {movements.length === 0 && <div className="muted small">기록된 입출고가 없어요.</div>}
      {movements.map((m) => (
        <div key={m.id} className="pda-card">
          <div className="row between">
            <span>{m.product}</span>
            <strong className="nowrap">
              {m.quantity > 0 ? '+' : ''}
              {count(m.quantity)}개
            </strong>
          </div>
          <div className="small muted">
            {m.at} · {m.reason}
            {m.orderId ? ` · 주문 ${m.orderId}` : ''}
          </div>
        </div>
      ))}
    </div>
  );
}
