import { useMemo, useState } from 'react';
import { useStore } from 'zustand';
import { config } from '../../config';
import { CATEGORY_META, JOB_META } from '../../domain/types';
import { NPC_STATE_LABEL, type TaskType } from '../../game/npc/types';
import { getGameServices, hasGameServices } from '../../game/services';
import { PLAYER_JOB_LABEL } from '../../game/work/PlayerWork';
import { SLOT_BY_CODE } from '../../game/world/racks';
import { localWms } from '../../mock/localWms';
import { useGameStore, type PdaTab } from '../../state/gameStore';
import { TransferDesk } from '../center/CenterViews';
import { CenterStock, MovementLog } from '../center/StockViews';
import { WORK_STARTS, WorkSteps } from '../work/WorkPanel';

const MENU: { id: PdaTab; label: string; icon: string }[] = [
  { id: 'home', label: '홈', icon: '🏠' },
  ...(config.center
    ? [
        { id: 'transfer' as const, label: '입고·출고', icon: '🗺️' },
        { id: 'stock' as const, label: '센터 재고', icon: '🏬' },
        { id: 'movements' as const, label: '입출고 이력', icon: '🧾' },
      ]
    : []),
  { id: 'tasks', label: '작업 지시', icon: '📋' },
  { id: 'inbound', label: '입고', icon: '🚚' },
  { id: 'putaway', label: '적치', icon: '📦' },
  { id: 'inventory', label: '재고 조회', icon: '🔍' },
  { id: 'picking', label: '피킹', icon: '🛒' },
  { id: 'inspection', label: '검수', icon: '✅' },
  { id: 'packing', label: '포장', icon: '🎁' },
  { id: 'shipping', label: '출고', icon: '🚛' },
  { id: 'history', label: '작업 이력', icon: '🕘' },
];

const TAB_TASK_TYPES: Partial<Record<PdaTab, { types: TaskType[]; title: string }>> = {
  putaway: { types: ['PUTAWAY'], title: '적치' },
  picking: { types: ['PICKING'], title: '피킹' },
  inspection: { types: ['INBOUND_RECEIVE', 'PACKING'], title: '검수' },
  packing: { types: ['PACKING'], title: '포장' },
  shipping: { types: ['SHIPPING'], title: '출고' },
};

/** The player's own work: steps, next station and cancel (gives the work back to the WMS queue). */
function MyWork({ onlyTypes }: { onlyTypes?: TaskType[] }) {
  const work = useGameStore((s) => s.work);
  const acting = useGameStore((s) => s.action !== null);
  const checkedIn = useGameStore((s) => s.worker.checkedIn);
  if (onlyTypes && (!work || !onlyTypes.includes(work.type))) return null;
  if (!work) {
    return (
      <div className="pda-card">
        <strong>내 작업 없음</strong>
        <div className="small muted">{checkedIn ? '손이 비어 있어요. 아래 위치에서 E를 누르면 작업이 시작돼요.' : '출근 체크(직원 출입구) 후 작업을 받을 수 있어요.'}</div>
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
  const cancel = () => {
    if (!hasGameServices()) return;
    const message = getGameServices().playerWork.cancel();
    if (message) {
      useGameStore.getState().toast(message);
      useGameStore.getState().log(`[작업 취소] ${message}`);
    }
  };
  return (
    <div className="pda-card my-work">
      <div className="row between">
        <strong>{work.title}</strong>
        <span className="pill pill-me">내 작업 · {PLAYER_JOB_LABEL[work.type]}</span>
      </div>
      <WorkSteps work={work} />
      <div className="work-next">▶ {work.next}</div>
      {work.cancelNote && <div className="small warn-text">{work.cancelNote}</div>}
      <button className="pda-button danger" onClick={cancel} disabled={acting}>
        작업 취소 · 반납
      </button>
    </div>
  );
}

function LiveTasks({ types, title }: { types: TaskType[]; title: string }) {
  const npcs = useGameStore((s) => s.npcs).filter((n) => n.taskType && types.includes(n.taskType));
  return (
    <div className="pda-section">
      <MyWork onlyTypes={types} />
      <div className="pda-note">현장 NPC들의 진행 중인 {title} 작업이에요. 직접 하려면 '작업 지시'의 시작 위치에서 E를 누르세요.</div>
      {npcs.length === 0 && <div className="muted small">진행 중인 {title} 작업이 없어요.</div>}
      {npcs.map((n) => (
        <div key={n.code} className="pda-card">
          <div className="row between">
            <strong>{n.taskTitle}</strong>
            <span className="pill">{NPC_STATE_LABEL[n.state]}</span>
          </div>
          <div className="small muted">
            {n.name} · {JOB_META[n.job].name} · {n.stepLabel}
          </div>
        </div>
      ))}
    </div>
  );
}

function Inventory() {
  const pdaLocations = useGameStore((s) => s.pdaLocations);
  const inventory = useStore(localWms, (s) => s.inventory);
  const products = useStore(localWms, (s) => s.products);
  const [query, setQuery] = useState('');

  const rows = useMemo(() => {
    const q = query.trim().toUpperCase();
    if (q) {
      const bySku = Object.values(inventory).filter((r) => r.sku.toUpperCase().includes(q) || products[r.sku]?.barcode === q || products[r.sku]?.name.includes(query.trim()));
      const byLoc = Object.values(inventory).filter((r) => r.locationCode.startsWith(q));
      return [...new Map([...byLoc, ...bySku].map((r) => [r.locationCode, r])).values()].slice(0, 40).map((r) => ({ code: r.locationCode, record: r }));
    }
    return (pdaLocations ?? []).map((code) => ({ code, record: inventory[code] }));
  }, [query, inventory, products, pdaLocations]);

  return (
    <div className="pda-section">
      <input className="pda-input" placeholder="로케이션·SKU·바코드·상품명 (스캔)" value={query} onChange={(e) => setQuery(e.target.value)} />
      {!query && pdaLocations && <div className="small muted">선택한 랙 칸의 로케이션 (아래층부터)</div>}
      {!query && !pdaLocations && <div className="small muted">랙 앞에서 E를 누르거나 코드를 입력하세요. 예: A01-01-01, COS-1001</div>}
      {rows.map(({ code, record }) => {
        const product = record ? products[record.sku] : undefined;
        const slot = SLOT_BY_CODE.get(code);
        return (
          <div key={code} className="pda-card">
            <div className="row between">
              <code>{code}</code>
              <span className="muted small">{slot ? `${slot.kind === 'STORAGE' ? '보관' : '피킹'} · ${slot.level}층` : ''}</span>
            </div>
            {record && record.quantity > 0 ? (
              <div className="row between">
                <span>
                  <span className="job-dot" style={{ background: product ? CATEGORY_META[product.category]?.color : '#999' }} />
                  {product?.name ?? record.sku} <span className="muted small">{record.sku}</span>
                </span>
                <strong>{record.quantity}개</strong>
              </div>
            ) : (
              <div className="muted small">빈 로케이션</div>
            )}
          </div>
        );
      })}
    </div>
  );
}

function Inbound() {
  const asns = useStore(localWms, (s) => s.asns);
  const received = useStore(localWms, (s) => s.asnReceived);
  const products = useStore(localWms, (s) => s.products);
  return (
    <div className="pda-section">
      {asns.length === 0 && <div className="muted small">도착한 입고 트럭이 없어요.</div>}
      {asns.slice(-8).map((a) => {
        const expected = a.items.reduce((s, i) => s + i.expectedQuantity, 0);
        const got = a.items.reduce((s, i) => s + (received[a.asnNumber]?.[i.sku] ?? 0), 0);
        return (
          <div key={a.asnNumber} className="pda-card">
            <div className="row between">
              <strong>{a.asnNumber}</strong>
              <span className={got >= expected ? 'pill pill-ok' : 'pill'}>{got >= expected ? '입고 완료' : got > 0 ? '검수 중' : '도착'}</span>
            </div>
            <div className="small muted">
              {a.supplierCode} · 도크 {a.dock} · {got}/{expected}개
            </div>
            <div className="bar">
              <div className="bar-fill" style={{ width: `${Math.min(100, (got / Math.max(1, expected)) * 100)}%` }} />
            </div>
            <div className="small">{a.items.map((i) => `${products[i.sku]?.name ?? i.sku} ${i.expectedQuantity}`).join(' · ')}</div>
          </div>
        );
      })}
    </div>
  );
}

function Home() {
  const worker = useGameStore((s) => s.worker);
  const zone = useGameStore((s) => s.zone);
  const setTab = useGameStore((s) => s.setPdaTab);
  return (
    <div className="pda-section">
      <div className="pda-card">
        <strong>{worker.title}</strong>
        <div className="small muted">
          {worker.id} · {worker.checkedIn ? '출근 완료' : '출근 전 — 직원 출입구 출근 체크기에서 E'}
        </div>
        <div className="small muted">현재 위치: {zone ?? '메인 통로'}</div>
      </div>
      <div className="pda-grid">
        {MENU.filter((m) => m.id !== 'home').map((m) => (
          <button key={m.id} className="pda-app" onClick={() => setTab(m.id)}>
            <span className="pda-icon">{m.icon}</span>
            <span>{m.label}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

function Tasks() {
  const tasks = useGameStore((s) => s.tasks);
  return (
    <div className="pda-section">
      <MyWork />
      <div className="pda-note">오늘은 첫 출근일! 물류센터 각 구역을 둘러보고, 입고부터 출고까지 직접 한 건씩 처리해 보세요.</div>
      {tasks.map((t) => (
        <div key={t.id} className="pda-card row between">
          <span>{t.title}</span>
          <span className={t.done ? 'pill pill-ok' : 'pill'}>{t.done ? '완료' : `+${t.xp}XP`}</span>
        </div>
      ))}
    </div>
  );
}

function History() {
  const history = useGameStore((s) => s.history);
  return (
    <div className="pda-section">
      {history.length === 0 && <div className="muted small">아직 기록이 없어요.</div>}
      {history.map((h, i) => (
        <div key={i} className="pda-card small">
          <span className="muted">{h.at}</span> {h.text}
        </div>
      ))}
    </div>
  );
}

/** F: handheld PDA overlay (PRD §7). Only the center's 입고·출고 tab changes business data. */
export function PDA() {
  const open = useGameStore((s) => s.pdaOpen);
  const tab = useGameStore((s) => s.pdaTab);
  const setTab = useGameStore((s) => s.setPdaTab);
  const close = useGameStore((s) => s.closePda);
  if (!open) return null;
  const current = MENU.find((m) => m.id === tab) ?? MENU[0];
  const live = TAB_TASK_TYPES[tab];
  return (
    <div className="pda">
      <div className="pda-status row between small">
        <span>VW-PDA · WORKER-001</span>
        <span>📶 🔋 92%</span>
      </div>
      <div className="pda-header row between">
        {tab !== 'home' ? (
          <button className="pda-back" onClick={() => setTab('home')}>
            ‹ 홈
          </button>
        ) : (
          <span />
        )}
        <strong>
          {current.icon} {current.label}
        </strong>
        <button className="pda-back" onClick={close}>
          ✕
        </button>
      </div>
      <div className="pda-body">
        {tab === 'home' && <Home />}
        {tab === 'transfer' && <TransferDesk />}
        {tab === 'stock' && <CenterStock />}
        {tab === 'movements' && <MovementLog />}
        {tab === 'tasks' && <Tasks />}
        {tab === 'inventory' && <Inventory />}
        {tab === 'inbound' && <Inbound />}
        {tab === 'history' && <History />}
        {live && <LiveTasks types={live.types} title={live.title} />}
      </div>
      <div className="pda-footer small muted">F 닫기 · 3D 화면은 계속 진행됩니다</div>
    </div>
  );
}
