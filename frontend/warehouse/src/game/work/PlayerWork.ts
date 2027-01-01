/**
 * The player's own warehouse work (receiving → putaway → picking → packing → shipping).
 *
 * Same contract as the NPCs: the worker takes a unit of work from the WMS (PlayerWorkPort), carries it
 * between stations and reports a WmsCommand at each confirmation step. The WMS — the local simulation
 * in mock mode, the FastAPI server in API mode — decides the outcome: an action only changes what the
 * player holds once the WMS accepted it. This class keeps track of what the player is holding and which
 * station comes next. It has no rendering dependency, so it is unit-tested.
 *
 * Steps that are a skill in real life (scanning, counting, picking the right SKU, sealing a box…) come
 * with a mini-game spec; the mini-game only scores the player, the WMS outcome stays the same.
 */
import type { WmsCommand } from '../../domain/events';
import { openTo, type LocalWms, type QueueEntry } from '../../mock/localWms';
import { sequence, andThen, type Maybe } from '../../wms/maybe';
import { pickRoute } from '../../wms/plans';
import type { HeldWork, PlayerWorkPort, PutawayUnit, ReceivingUnit, Refusal } from '../../wms/playerPort';
import type { AnimName, CarryKind } from '../character/animation';
import { BALANCE } from '../minigames/balance';
import type { MiniGameSpec } from '../minigames/types';
import type { JobSize, MistakeCode } from '../score/ScoreBook';
import { dist } from '../world/geometry';
import { INTERACTABLES, SPOTS, type InteractableDef, type InteractableKind } from '../world/layout';
import { RACK_BY_ID, SLOT_BY_CODE, type SlotDef } from '../world/racks';
import { MiniGameSpecs } from './miniGameSpecs';

export type PlayerJobType = 'INBOUND_RECEIVE' | 'PUTAWAY' | 'PICKING' | 'PACKING' | 'SHIPPING';

export const PLAYER_JOB_LABEL: Record<PlayerJobType, string> = {
  INBOUND_RECEIVE: '입고 검수',
  PUTAWAY: '적치',
  PICKING: '피킹',
  PACKING: '포장',
  SHIPPING: '출고',
};

/** Experience for one finished unit of work (shipping: per parcel). */
export const PLAYER_JOB_XP: Record<PlayerJobType, number> = {
  INBOUND_RECEIVE: 120,
  PUTAWAY: 120,
  PICKING: 150,
  PACKING: 150,
  SHIPPING: 100,
};

export interface PickLine {
  sku: string;
  quantity: number;
  location: string;
  picked: boolean;
}

interface Parcel {
  task?: string;
  orderNumber: string;
  weightKg: number;
  shipped: boolean;
}

type Job =
  | { type: 'INBOUND_RECEIVE'; stage: 'TO_TABLE' | 'TO_CONVEYOR'; carton: ReceivingUnit; table: string }
  | { type: 'PUTAWAY'; carton: PutawayUnit; location: string }
  | { type: 'PICKING'; task?: string; orderNumber: string; lines: PickLine[] }
  | { type: 'PACKING'; task?: string; orderNumber: string; stage: 'TO_STATION' | 'INSPECTED'; station: string }
  /** Parcels of the same dock, stacked in the arms (up to BALANCE.maxStack). */
  | { type: 'SHIPPING'; dock: string; parcels: Parcel[] };

/** WMS task number of a single-task job (API mode). */
const taskOf = (job: Job): string | undefined => (job.type === 'INBOUND_RECEIVE' || job.type === 'PUTAWAY' ? job.carton.task : job.type === 'SHIPPING' ? undefined : job.task);

/** The work units the player holds (shipping: one per parcel). */
function held(job: Job): HeldWork[] {
  switch (job.type) {
    case 'INBOUND_RECEIVE':
      return [{ type: job.type, unit: job.carton }];
    case 'PUTAWAY':
      return [{ type: job.type, unit: job.carton }];
    case 'PICKING':
      return [{ type: job.type, unit: { task: job.task, orderNumber: job.orderNumber, lines: job.lines } }];
    case 'PACKING':
      return [{ type: job.type, unit: { task: job.task, orderNumber: job.orderNumber } }];
    case 'SHIPPING':
      return job.parcels.filter((p) => !p.shipped).map((p) => ({ type: job.type, unit: { task: p.task, orderNumber: p.orderNumber, dock: job.dock } }));
  }
}

/** Refusals meaning the WMS no longer has this work for the player (released by a restart, closed…). */
const LOST_WORK = new Set(['TASK_NOT_ACTIVE', 'NOT_ASSIGNED', 'UNKNOWN_TASK', 'NO_TASK']);

/** What the player is looking at when pressing E (an interactable of the layout). */
export interface WorkTarget {
  kind: InteractableKind;
  entityId?: string;
  locations?: string[];
}

export type Tone = 'info' | 'success' | 'warn';

export interface WorkResult {
  message: string;
  tone: Tone;
  /** Set when a whole unit of work was finished. */
  completed?: PlayerJobType;
  xp?: number;
}

export type WorkOutcome =
  /** Not a work interaction: the caller keeps its default behaviour (lookup, status toast…). */
  | { kind: 'none' }
  | { kind: 'message'; message: string; tone: Tone }
  /**
   * A timed action (the player stands still and animates); `finish` applies it to the WMS (API mode:
   * async). With a `minigame`, the action lasts until the mini-game is played.
   */
  | { kind: 'action'; label: string; anim: AnimName; duration: number; finish: () => Maybe<WorkResult>; minigame?: MiniGameSpec };

/** What happened to the player's work, for the score. */
export type WorkEvent =
  | { type: 'started'; job: PlayerJobType }
  | { type: 'finished'; job: PlayerJobType; size: JobSize; title: string }
  | { type: 'cancelled'; job: PlayerJobType }
  /** The WMS took the work away (no fault of the player). */
  | { type: 'lost'; job: PlayerJobType }
  | { type: 'mistake'; code: MistakeCode };

/** What the player carries in the arms (the balance game for heavy loads). */
export interface CarryLoad {
  weightKg: number;
  /** Parcels stacked (1 for a carton or a tote). */
  count: number;
  label: string;
}

export interface WorkMarker {
  x: number;
  y: number;
  z: number;
  label: string;
  /** Box to highlight (a rack slot). */
  highlight?: { x: number; y: number; z: number; w: number; h: number; d: number };
}

export interface WorkView {
  type: PlayerJobType;
  title: string;
  steps: { label: string; done: boolean }[];
  next: string;
  target: WorkMarker | null;
  cancelNote: string | null;
}

interface Planned {
  /** Prompt shown above the object (null keeps the object's default label). */
  prompt: string | null;
  run: () => WorkOutcome;
}

export interface PlayerWorkOptions {
  actor: string;
  /** Work can only be taken after checking in at the time clock. */
  onDuty: () => boolean;
  now?: () => number;
  /** Layout of the mini-games (seeded in tests). */
  random?: () => number;
  onEvent?: (event: WorkEvent) => void;
}

const anchorOf = (kind: InteractableKind, entityId?: string): InteractableDef | undefined =>
  INTERACTABLES.find((d) => d.kind === kind && (entityId === undefined || d.ref.entityId === entityId));

const RECEIVING_TABLES = INTERACTABLES.filter((d) => d.kind === 'WORK_TABLE' && d.ref.entityId.startsWith('RECV'));

const marker = (def: InteractableDef | undefined, label: string): WorkMarker | null =>
  def ? { x: def.anchor.x, y: def.anchor.y + 0.5, z: def.anchor.z, label } : null;

const kg = (w: number) => `${w.toFixed(1)}kg`;

function slotMarker(slot: SlotDef): WorkMarker {
  const rack = RACK_BY_ID.get(slot.rackId);
  const top = rack ? rack.height : slot.y + 1;
  const w = rack ? rack.depth : 1;
  const d = rack ? rack.bayWidth : 1;
  const h = rack ? rack.levelHeight : 1;
  return { x: slot.x, y: top + 0.9, z: slot.z, label: slot.code, highlight: { x: slot.x, y: slot.y, z: slot.z, w: w + 0.08, h: h - 0.1, d: d - 0.08 } };
}

export class PlayerWork {
  carry: CarryKind = null;
  /** Units of work finished this session (shipping: parcels). */
  completed = 0;
  private job: Job | null = null;
  private readonly listeners = new Set<() => void>();
  private readonly now: () => number;
  private readonly specs: MiniGameSpecs;

  constructor(
    /** Read-only view of the WMS (the local simulation, or the API mirror). */
    private readonly wms: LocalWms,
    private readonly port: PlayerWorkPort,
    private readonly options: PlayerWorkOptions,
  ) {
    this.now = options.now ?? (() => Date.now() / 1000);
    this.specs = new MiniGameSpecs(wms, options.random ?? Math.random);
  }

  get jobType(): PlayerJobType | null {
    return this.job?.type ?? null;
  }

  subscribe(listener: () => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  /** Prompt for the object in reach, or null to keep its default label. */
  prompt(target: WorkTarget): string | null {
    return this.plan(target)?.prompt ?? null;
  }

  interact(target: WorkTarget): WorkOutcome {
    return this.plan(target)?.run() ?? { kind: 'none' };
  }

  /** The load in the player's arms (null: hands free or pushing the pick cart). */
  load(): CarryLoad | null {
    const job = this.job;
    if (!job) return null;
    switch (job.type) {
      case 'INBOUND_RECEIVE':
      case 'PUTAWAY':
        return { weightKg: this.specs.cartonWeight(job.carton.sku, job.carton.quantity), count: 1, label: `${this.name(job.carton.sku)} ${job.carton.quantity}개 박스` };
      case 'PACKING':
        return job.stage === 'TO_STATION' ? { weightKg: this.specs.parcelWeight(job.orderNumber) + 0.5, count: 1, label: '피킹 토트' } : null;
      case 'SHIPPING': {
        const left = job.parcels.filter((p) => !p.shipped);
        return left.length ? { weightKg: left.reduce((s, p) => s + p.weightKg, 0), count: left.length, label: `택배 ${left.length}개` } : null;
      }
      default:
        return null;
    }
  }

  /** Gives the current work back to the WMS queues. Returns what happened, or null without work. */
  cancel(): string | null {
    const job = this.job;
    if (!job) return null;
    for (const unit of held(job)) this.port.release(unit);
    let message: string;
    switch (job.type) {
      case 'INBOUND_RECEIVE':
        message = '입고 박스를 도크에 다시 내려놨어요.';
        break;
      case 'PUTAWAY':
        message = '박스를 적치 대기 팔레트에 반납했어요.';
        break;
      case 'PICKING': {
        const partial = job.lines.some((l) => l.picked);
        message = partial && this.transferOf(job.orderNumber) ? `${job.orderNumber} 박스를 PACK-IN으로 넘겼어요.` : partial ? `${job.orderNumber}은(는) 일부 피킹된 주문이라 관리자 확인(PICK_EXCEPTION)으로 넘어갔어요.` : `${job.orderNumber}을(를) 주문 대기열로 되돌렸어요.`;
        break;
      }
      case 'PACKING':
        message = '토트를 PACK-IN에 반납했어요.';
        break;
      case 'SHIPPING':
        message = job.parcels.length > 1 ? `택배 ${job.parcels.length}개를 분류 라인에 반납했어요.` : '택배를 분류 라인에 반납했어요.';
        break;
    }
    this.job = null;
    this.carry = null;
    this.changed();
    this.emit({ type: 'cancelled', job: job.type });
    return message;
  }

  view(): WorkView | null {
    const job = this.job;
    if (!job) return null;
    switch (job.type) {
      case 'INBOUND_RECEIVE': {
        const toTable = job.stage === 'TO_TABLE';
        return {
          type: job.type,
          title: `${job.carton.asnNumber} 입고 검수`,
          steps: [
            { label: `${job.carton.dock} 도크에서 박스 스캔 · 들기`, done: true },
            { label: `입고 검수대(${job.table}) 수량 검수 · ${this.name(job.carton.sku)} ${job.carton.quantity}개`, done: !toTable },
            { label: '입고 컨베이어에 올리기', done: false },
          ],
          next: toTable ? `입고 검수대 ${job.table}에서 E로 수량 검수` : '입고 컨베이어 투입구(검수대 북쪽)에서 E',
          target: toTable ? marker(anchorOf('WORK_TABLE', job.table), job.table) : marker(anchorOf('INBOUND_CONVEYOR'), '입고 컨베이어'),
          cancelNote: null,
        };
      }
      case 'PUTAWAY': {
        const slot = SLOT_BY_CODE.get(job.location);
        return {
          type: job.type,
          title: `${job.location} 적치`,
          steps: [
            { label: `적치 대기 팔레트에서 박스 들기 · ${this.name(job.carton.sku)} ${job.carton.quantity}개`, done: true },
            { label: `로케이션 ${job.location} (${slot?.level ?? '?'}층)에 적치`, done: false },
          ],
          next: `${job.location.slice(0, 3)} 랙 ${job.location.slice(-2)}번 칸 앞에서 E`,
          target: slot ? slotMarker(slot) : null,
          cancelNote: null,
        };
      }
      case 'PICKING': {
        const next = job.lines.find((l) => !l.picked);
        const slot = next ? SLOT_BY_CODE.get(next.location) : undefined;
        const transfer = this.transferOf(job.orderNumber);
        return {
          type: job.type,
          title: `${job.orderNumber} 피킹${transfer ? ` · ${transfer.to}행 박스` : ''}`,
          steps: [
            { label: '피킹 카트 연결', done: true },
            ...job.lines.map((l) => ({ label: `${l.location} · ${this.name(l.sku)} ${l.quantity}개`, done: l.picked })),
            { label: 'PACK-IN에 토트 내려놓기', done: false },
          ],
          next: next ? `${next.location.slice(0, 3)} ${slot?.kind === 'STORAGE' ? '보관 랙' : '선반'} ${next.location.slice(-2)}번 칸 앞에서 E` : '포장 구역 입구 PACK-IN 토트 랙에서 E',
          target: slot ? slotMarker(slot) : marker(anchorOf('PACK_IN'), 'PACK-IN'),
          cancelNote: job.lines.some((l) => l.picked) && !this.transferOf(job.orderNumber) ? '일부 피킹한 주문을 취소하면 관리자 확인(예외) 대상이 돼요.' : null,
        };
      }
      case 'PACKING': {
        const inspected = job.stage === 'INSPECTED';
        return {
          type: job.type,
          title: `${job.orderNumber} 포장`,
          steps: [
            { label: 'PACK-IN에서 토트 집기', done: true },
            { label: `작업대에서 ${this.transferOf(job.orderNumber) ? '박스 라벨 확인' : '주문 상품 대조 · 박스 선택'}${inspected ? ` (${job.station})` : ''}`, done: inspected },
            { label: '테이핑 · 송장 부착', done: false },
          ],
          next: inspected ? `${job.station} 작업대에서 E로 포장` : `포장 작업대(${job.station} 추천)에서 E로 검수`,
          target: marker(anchorOf('PACKING_STATION', job.station), job.station),
          cancelNote: null,
        };
      }
      case 'SHIPPING': {
        const n = job.parcels.length;
        const weight = job.parcels.reduce((s, p) => s + p.weightKg, 0);
        return {
          type: job.type,
          title: `${job.parcels[0].orderNumber}${n > 1 ? ` 외 ${n - 1}건` : ''} 출고`,
          steps: [
            { label: `${job.dock} 분류 라인에서 택배 집기 · ${n}개 (${kg(weight)})`, done: true },
            { label: `${job.dock} 상차 · 송장 스캔${n > 1 ? ` ${n}건` : ''}`, done: false },
          ],
          next: `출고 도크 ${job.dock} 셔터 앞에서 E${n < BALANCE.maxStack ? ` · 분류 라인에서 E로 택배 더 쌓기 (최대 ${BALANCE.maxStack}개)` : ''}`,
          target: marker(anchorOf('OUTBOUND_DOCK', job.dock), `${job.dock} 상차`),
          cancelNote: null,
        };
      }
    }
  }

  // ------------------------------------------------------------------ interaction rules

  private plan(t: WorkTarget): Planned | null {
    const job = this.job;
    const wms = this.wms.getState();
    const now = this.now();
    const free = (e: QueueEntry) => !e.reservedBy && !e.taken && !e.held && e.availableAt <= now && openTo(wms, e.orderNumber, 'player');
    switch (t.kind) {
      case 'INBOUND_DOCK': {
        if (job) return null;
        const dock = t.entityId ?? 'IN-01';
        if (this.noTruck(dock)) return { prompt: `${dock} · 트럭 없음`, run: () => info('아직 트럭이 없어요. 입고 트럭이 도착하면 여기서 박스를 내릴 수 있어요.') };
        const asn = wms.asns.find((a) => a.asnNumber === wms.docks?.[dock]);
        if (asn) {
          const expected = asn.items.reduce((s, i) => s + i.expectedQuantity, 0);
          const received = Object.values(wms.asnReceived[asn.asnNumber] ?? {}).reduce((s, n) => s + n, 0);
          const carried = wms.inboundReservations.filter((r) => r.asnNumber === asn.asnNumber).reduce((s, r) => s + r.quantity, 0);
          if (expected - received - carried <= 0) return { prompt: `${dock} · 남은 박스 없음`, run: () => info('이 트럭의 남은 박스는 다른 작업자가 옮기고 있어요.') };
        }
        return { prompt: `${dock} 입고 박스 스캔 · 들기 (입고 검수 시작)`, run: () => this.start('바코드 스캔 · 박스 들기', 'scan', 2.0, () => this.startReceiving(dock), () => this.specs.cartonLabel(dock)) };
      }
      case 'WORK_TABLE': {
        if (job?.type !== 'INBOUND_RECEIVE' || !t.entityId?.startsWith('RECV')) return null;
        const table = t.entityId;
        if (job.stage === 'TO_CONVEYOR') return { prompt: null, run: () => warn('이미 검수했어요. 입고 컨베이어 투입구에 올리세요.') };
        const name = this.name(job.carton.sku);
        return {
          prompt: `${table} 수량 검수 · ${name} ${job.carton.quantity}개`,
          run: () =>
            this.step(
              job,
              `${name} ${job.carton.quantity}개 수량 검수`,
              'inspect',
              3.0,
              () => {
                this.job = { ...job, stage: 'TO_CONVEYOR', table };
                this.changed();
                return { message: `검수 완료 · ${name} ${job.carton.quantity}개 일치. 입고 컨베이어 투입구에 올리세요.`, tone: 'info' };
              },
              this.specs.count(job.carton.sku, job.carton.quantity),
            ),
        };
      }
      case 'INBOUND_CONVEYOR': {
        if (job?.type !== 'INBOUND_RECEIVE') return { prompt: null, run: () => info('검수를 마친 입고 박스를 올리는 곳이에요. 컨베이어가 적치 대기 팔레트까지 옮겨요.') };
        if (job.stage === 'TO_TABLE') return { prompt: '입고 컨베이어 · 먼저 수량 검수가 필요해요', run: () => this.mistake('NOT_INSPECTED', `먼저 입고 검수대(${job.table})에서 수량을 검수하세요.`) };
        const c = job.carton;
        return {
          prompt: '입고 컨베이어에 박스 올리기 (입고 확정)',
          run: () =>
            this.step(
              job,
              '컨베이어에 박스 올리기',
              'pick',
              1.2,
              () =>
                this.confirm(job, { type: 'INBOUND_RECEIVED', asnNumber: c.asnNumber, sku: c.sku, quantity: c.quantity, cartonId: c.cartonId }, () =>
                  this.finishJob('INBOUND_RECEIVE', `입고 확정 · ${c.asnNumber} ${this.name(c.sku)} ${c.quantity}개. 박스가 적치 대기 팔레트로 이동해요.`),
                ),
              this.specs.conveyor(c.sku),
            ),
        };
      }
      case 'PUTAWAY_STAGE': {
        if (job) return { prompt: null, run: () => this.busy() };
        const waiting = wms.putawayQueue.filter((c) => !c.reservedBy && c.takenAt === null);
        const ready = waiting.filter((c) => c.availableAt <= now).length;
        if (ready === 0) {
          const moving = waiting.length;
          return { prompt: `적치 대기 박스 없음${moving ? ` (컨베이어 이동 중 ${moving}개)` : ''}`, run: () => info(moving ? '입고 박스가 컨베이어로 오는 중이에요. 잠시 후 다시 시도하세요.' : '적치할 박스가 없어요. 입고 검수가 끝나면 컨베이어로 넘어와요.') };
        }
        return { prompt: `적치 대기 박스 ${ready}개 · 박스 들기 (적치 시작)`, run: () => this.start('박스 들기 · 로케이션 지시 수신', 'pick', 1.4, () => this.startPutaway()) };
      }
      case 'RACK_BAY': {
        if (job?.type === 'PICKING' && this.transferOf(job.orderNumber)) return this.planPick(job, t);
        if (job?.type !== 'PUTAWAY') return null;
        const c = job.carton;
        if (!t.locations?.includes(job.location)) {
          return { prompt: `지시 로케이션 ${job.location} (이 칸 아님)`, run: () => this.mistake('WRONG_LOCATION', `로케이션 불일치 · 이 칸이 아니에요. 지시 로케이션은 ${job.location}입니다.`) };
        }
        const level = SLOT_BY_CODE.get(job.location)?.level ?? 1;
        return {
          prompt: `${job.location}에 적치 · ${this.name(c.sku)} ${c.quantity}개`,
          run: () =>
            this.step(
              job,
              `로케이션 ${job.location} 스캔 · 적치`,
              'pick',
              2.2,
              () =>
                this.confirm(job, { type: 'PUTAWAY_COMPLETED', cartonId: c.cartonId, locationCode: job.location, sku: c.sku, quantity: c.quantity }, () => {
                  const total = this.wms.getState().inventory[job.location]?.quantity ?? c.quantity;
                  return this.finishJob('PUTAWAY', `적치 완료 · ${job.location}에 ${this.name(c.sku)} ${c.quantity}개 (현재 ${total}개)`);
                }),
              this.specs.slot(job.location, level, this.specs.cartonWeight(c.sku, c.quantity)),
            ),
        };
      }
      case 'PICK_CART': {
        if (job?.type === 'PICKING') {
          const left = job.lines.filter((l) => !l.picked).length;
          return { prompt: null, run: () => info(left ? `피킹 중이에요. 남은 로케이션 ${left}곳.` : '피킹을 마쳤어요. PACK-IN에 토트를 내려놓으세요.') };
        }
        if (job) return { prompt: null, run: () => this.busy() };
        if (wms.docks && !wms.orders.slice(wms.orderCursor).some((o) => openTo(wms, o.orderNumber, 'player'))) return { prompt: '피킹할 박스 없음', run: () => info('지금 꺼낼 박스가 없어요. 다른 센터로 보낼 이동이 등록되면 피킹이 생겨요.') };
        return { prompt: '피킹 카트 연결 (주문 피킹 시작)', run: () => this.start('카트 연결 · 피킹 리스트 수신', 'pick', 1.0, () => this.startPicking()) };
      }
      case 'PICK_BAY': {
        if (job?.type !== 'PICKING') return null;
        return this.planPick(job, t);
      }
      case 'PACK_IN': {
        if (job?.type === 'PICKING') {
          const left = job.lines.filter((l) => !l.picked).length;
          if (left) return { prompt: `PACK-IN · 아직 피킹 ${left}곳 남음`, run: () => warn(`아직 피킹하지 않은 로케이션이 ${left}곳 있어요.`) };
          return {
            prompt: `피킹 토트 내려놓기 (${job.orderNumber})`,
            run: () =>
              this.step(job, '피킹 토트 하차', 'pick', 1.3, () =>
                this.confirm(job, { type: 'PICKING_COMPLETED', orderNumber: job.orderNumber }, () =>
                  this.finishJob('PICKING', `피킹 완료 · ${job.orderNumber} 토트를 PACK-IN에 내려놨어요. 카트는 자동 반납돼요.`, { lines: job.lines.length }),
                ),
              ),
          };
        }
        if (job) return { prompt: null, run: () => this.busy() };
        const ready = wms.packQueue.filter(free).length;
        if (ready === 0) return { prompt: 'PACK-IN · 포장 대기 토트 없음', run: () => info('포장할 토트가 없어요. 피킹이 끝난 토트가 여기로 와요.') };
        return { prompt: `포장 대기 토트 ${ready}개 · 토트 집기 (포장 시작)`, run: () => this.start('토트 집기', 'pick', 1.1, () => this.startPacking()) };
      }
      case 'PACKING_STATION': {
        if (job?.type !== 'PACKING') return null;
        const station = t.entityId ?? job.station;
        if (job.stage === 'TO_STATION') {
          return {
            prompt: this.transferOf(job.orderNumber) ? `${station} · 박스 라벨 확인` : `${station} · 주문 상품 대조 · 박스 선택`,
            run: () =>
              this.step(
                job,
                this.transferOf(job.orderNumber) ? '박스 라벨 · 도착 센터 확인' : '주문 내역과 상품 대조 · 박스 선택',
                'inspect',
                2.4,
                () => {
                  this.job = { ...job, stage: 'INSPECTED', station };
                  this.carry = null;
                  this.changed();
                  return { message: `검수 완료 · ${job.orderNumber}. 같은 작업대에서 E로 포장하고 송장을 붙이세요.`, tone: 'info' };
                },
                this.packCheck(job.orderNumber),
              ),
          };
        }
        if (station !== job.station) return { prompt: `${job.station}에서 포장을 마저 하세요`, run: () => this.mistake('WRONG_STATION', `${job.orderNumber} 상품은 ${job.station} 작업대에 있어요.`) };
        return {
          prompt: `${station} · 테이핑 · 송장 부착`,
          run: () =>
            this.step(
              job,
              '박스 포장 · 테이핑 · 송장 부착',
              'pack',
              3.5,
              () =>
                this.confirm(job, { type: 'PACKING_COMPLETED', orderNumber: job.orderNumber, station }, () => {
                  const dock = this.wms.getState().shipQueue.find((e) => e.orderNumber === job.orderNumber)?.dock;
                  return this.finishJob('PACKING', `포장 완료 · ${job.orderNumber}. 택배가 ${dock ?? '출고'} 분류 라인으로 이동해요.`);
                }),
              this.specs.tape(job.orderNumber),
            ),
        };
      }
      case 'SHIPPING_DOCK': {
        const dock = t.entityId ?? 'OUT-01';
        const ready = wms.shipQueue.filter((e) => e.dock === dock && free(e)).length;
        if (job?.type === 'SHIPPING') {
          const n = job.parcels.length;
          if (dock !== job.dock) return { prompt: `${dock} 분류 라인 · 들고 있는 택배는 ${job.dock}`, run: () => warn(`다른 도크 택배는 함께 들 수 없어요. 택배를 ${job.dock} 상차 도크(셔터 앞)로 옮기세요.`) };
          if (ready === 0) return { prompt: null, run: () => warn(`택배를 ${job.dock} 상차 도크(셔터 앞)로 옮기세요.`) };
          if (n >= BALANCE.maxStack) return { prompt: `택배 ${n}개 · 더 쌓을 수 없어요`, run: () => warn(`택배는 한 번에 ${BALANCE.maxStack}개까지 들 수 있어요. ${job.dock} 상차 도크로 가세요.`) };
          return { prompt: `택배 하나 더 쌓기 (${n} → ${n + 1}개) · 무거울수록 균형 주의`, run: () => this.step(job, '택배 쌓기', 'pick', 0.9, () => this.addParcel(job)) };
        }
        if (job) return null;
        if (ready === 0) return null;
        return { prompt: `${dock} 분류 라인 택배 ${ready}개 · 택배 집기 (출고 시작)`, run: () => this.start('택배 집기', 'pick', 1.1, () => this.startShipping(dock)) };
      }
      case 'OUTBOUND_DOCK': {
        if (job?.type !== 'SHIPPING') return null;
        const dock = t.entityId ?? '';
        if (dock !== job.dock) return { prompt: `이 택배는 ${job.dock} 출고분`, run: () => this.mistake('WRONG_DOCK', `도크 불일치 · ${job.parcels[0].orderNumber}은(는) ${job.dock} 도크로 나가요.`) };
        if (this.noTruck(dock)) return { prompt: `${dock} · 트럭을 기다리는 중`, run: () => warn('아직 트럭이 도크에 없어요. 트럭이 들어오면 실을 수 있어요.') };
        const left = job.parcels.filter((p) => !p.shipped);
        return {
          prompt: `${dock} 상차 · 송장 스캔${left.length > 1 ? ` ${left.length}건` : ''}`,
          run: () =>
            this.step(
              job,
              `${dock} 상차 · 출고 확정 스캔`,
              'scan',
              1.5,
              () => this.shipAll(job, dock),
              this.specs.waybills(
                left.map((p) => p.orderNumber),
                dock,
              ),
            ),
        };
      }
      default:
        return null;
    }
  }

  /** Picking at a pick shelf, or at a storage rack for a whole transfer box. */
  private planPick(job: Extract<Job, { type: 'PICKING' }>, t: WorkTarget): Planned {
    const transfer = this.transferOf(job.orderNumber);
    const here = job.lines.filter((l) => !l.picked && t.locations?.includes(l.location));
    const next = job.lines.find((l) => !l.picked);
    if (here.length === 0) {
      return {
        prompt: next ? `다음 피킹 로케이션 ${next.location}` : '피킹 완료 · PACK-IN으로',
        run: () => (next ? this.mistake('WRONG_LOCATION', `이 칸에는 피킹할 상품이 없어요. 다음: ${next.location}`) : warn('피킹을 마쳤어요. PACK-IN에 토트를 내려놓으세요.')),
      };
    }
    const units = here.reduce((s, l) => s + l.quantity, 0);
    const first = here[0];
    return {
      prompt: `${first.location} 피킹 · ${this.name(first.sku)} ${first.quantity}개${here.length > 1 ? ` 외 ${here.length - 1}건` : ''}`,
      run: () =>
        this.step(
          job,
          `${this.name(first.sku)} ${units}개 피킹`,
          'pick',
          Math.min(4, 1.0 + 0.6 * units),
          () =>
            andThen(
              sequence(here, (line) =>
                andThen(this.port.report(job.task, { type: 'PICK_CONFIRMED', orderNumber: job.orderNumber, locationCode: line.location, sku: line.sku, quantity: line.quantity }), (refused) => {
                  if (!refused) line.picked = true;
                  return refused;
                }),
              ),
              (answers): WorkResult => {
                this.changed();
                const refused = answers.find((r): r is Refusal => r !== null);
                if (refused) return this.refused(job, refused);
                const remaining = job.lines.find((l) => !l.picked);
                return {
                  message: remaining ? `피킹 확인 · ${here.map((l) => l.location).join(', ')}. 다음: ${remaining.location}` : `피킹 완료! 포장 구역 입구 PACK-IN에 토트를 내려놓으세요.`,
                  tone: 'info',
                };
              },
            ),
          transfer ? this.specs.pickBox(here[0]) : this.specs.pick(here),
        ),
    };
  }

  // ------------------------------------------------------------------ job starts

  private startReceiving(dock: string): Maybe<WorkResult> {
    return andThen(this.port.claimReceiving(dock), (claimed): WorkResult => {
      if ('refusal' in claimed) return { message: claimed.refusal, tone: 'warn' };
      const carton = claimed.unit;
      const pallet = SPOTS.inboundPallet[dock] ?? SPOTS.receivingHome;
      const table = [...RECEIVING_TABLES].sort((a, b) => dist(a.anchor, pallet) - dist(b.anchor, pallet))[0]?.ref.entityId ?? 'RECV-01';
      this.begin({ type: 'INBOUND_RECEIVE', stage: 'TO_TABLE', carton, table }, 'box');
      return { message: `${carton.asnNumber} · ${this.name(carton.sku)} ${carton.quantity}개 박스를 들었어요 (${kg(this.specs.cartonWeight(carton.sku, carton.quantity))}). 입고 검수대 ${table}로 가져가세요.`, tone: 'info' };
    });
  }

  private startPutaway(): Maybe<WorkResult> {
    return andThen(this.port.claimPutaway(), (claimed): WorkResult => {
      if ('refusal' in claimed) return { message: claimed.refusal, tone: 'warn' };
      const carton = claimed.unit;
      const slot = SLOT_BY_CODE.get(carton.location);
      this.begin({ type: 'PUTAWAY', carton, location: carton.location }, 'box');
      return { message: `${this.name(carton.sku)} ${carton.quantity}개 (${kg(this.specs.cartonWeight(carton.sku, carton.quantity))}) · 지시 로케이션 ${carton.location} (${slot?.level ?? '?'}층). 표시된 칸으로 가세요.`, tone: 'info' };
    });
  }

  private startPicking(): Maybe<WorkResult> {
    return andThen(this.port.claimPicking(), (claimed): WorkResult => {
      if ('refusal' in claimed) return { message: claimed.refusal, tone: 'warn' };
      const order = claimed.unit;
      const located = order.lines.flatMap((l) => {
        const slot = SLOT_BY_CODE.get(l.location);
        return slot ? [{ ...l, slot }] : [];
      });
      if (located.length === 0) {
        this.port.release({ type: 'PICKING', unit: order });
        return { message: `${order.orderNumber}의 피킹 로케이션을 찾지 못했어요.`, tone: 'warn' };
      }
      // Nearest-neighbour route from the cart parking (same as the picking NPCs).
      const lines: PickLine[] = pickRoute(located).map((l) => ({ sku: l.sku, quantity: l.quantity, location: l.location, picked: false }));
      this.begin({ type: 'PICKING', task: order.task, orderNumber: order.orderNumber, lines }, 'cart');
      return { message: `${order.orderNumber} 피킹 리스트 ${lines.length}건 수신. 첫 로케이션: ${lines[0].location}`, tone: 'info' };
    });
  }

  private startPacking(): Maybe<WorkResult> {
    return andThen(this.port.claimPacking(), (claimed): WorkResult => {
      if ('refusal' in claimed) return { message: claimed.refusal, tone: 'warn' };
      const tote = claimed.unit;
      const station = this.port.packStation();
      this.begin({ type: 'PACKING', task: tote.task, orderNumber: tote.orderNumber, stage: 'TO_STATION', station }, 'tote');
      return { message: `${tote.orderNumber} 토트를 들었어요. 포장 작업대(${station} 추천)로 가세요.`, tone: 'info' };
    });
  }

  private startShipping(dock: string): Maybe<WorkResult> {
    return andThen(this.port.claimShipping(dock), (claimed): WorkResult => {
      if ('refusal' in claimed) return { message: claimed.refusal, tone: 'warn' };
      const parcel = claimed.unit;
      const weightKg = this.specs.parcelWeight(parcel.orderNumber);
      this.begin({ type: 'SHIPPING', dock: parcel.dock, parcels: [{ task: parcel.task, orderNumber: parcel.orderNumber, weightKg, shipped: false }] }, 'parcel');
      return { message: `${parcel.orderNumber} 택배를 들었어요 (${kg(weightKg)}). ${parcel.dock} 상차 도크(셔터 앞)로 가져가세요. 같은 라인 택배를 더 쌓으면 점수가 커지지만 균형 잡기가 어려워져요.`, tone: 'info' };
    });
  }

  /** One more parcel of the same dock on the stack. */
  private addParcel(job: Extract<Job, { type: 'SHIPPING' }>): Maybe<WorkResult> {
    return andThen(this.port.claimShipping(job.dock), (claimed): WorkResult => {
      if ('refusal' in claimed) return { message: claimed.refusal, tone: 'warn' };
      if (this.job !== job) {
        this.port.release({ type: 'SHIPPING', unit: claimed.unit });
        return { message: '작업이 바뀌어 택배를 되돌려 놨어요.', tone: 'warn' };
      }
      const parcels = [...job.parcels, { task: claimed.unit.task, orderNumber: claimed.unit.orderNumber, weightKg: this.specs.parcelWeight(claimed.unit.orderNumber), shipped: false }];
      this.job = { ...job, parcels };
      this.changed();
      const weight = parcels.reduce((s, p) => s + p.weightKg, 0);
      return { message: `택배 ${parcels.length}개를 쌓았어요 (${kg(weight)}). Q / R로 균형을 잡으며 ${job.dock} 상차 도크로 가세요.`, tone: 'info' };
    });
  }

  /** Loads every parcel in the arms (one confirmation each). */
  private shipAll(job: Extract<Job, { type: 'SHIPPING' }>, dock: string): Maybe<WorkResult> {
    const left = job.parcels.filter((p) => !p.shipped);
    return andThen(
      sequence(left, (p) =>
        andThen(this.port.report(p.task, { type: 'SHIPPING_COMPLETED', orderNumber: p.orderNumber, dock }), (refused) => {
          if (!refused) p.shipped = true;
          return refused;
        }),
      ),
      (answers): WorkResult => {
        const lost = left.filter((_, i) => answers[i] && LOST_WORK.has(answers[i]!.code));
        if (lost.length) job.parcels = job.parcels.filter((p) => !lost.includes(p));
        const shipped = job.parcels.filter((p) => p.shipped);
        const refusal = answers.find((r): r is Refusal => r !== null && !LOST_WORK.has(r.code));
        if (refusal || job.parcels.some((p) => !p.shipped)) {
          this.changed();
          return { message: `WMS 거절 · ${refusal?.message ?? '일부 택배를 상차하지 못했어요.'}`, tone: 'warn' };
        }
        if (shipped.length === 0) return this.lose(job, `WMS: ${answers.find((r) => r)?.message ?? '택배 작업이 해제됐어요.'} · 들고 있던 작업이 해제됐어요.`);
        const orders = shipped.map((p) => p.orderNumber);
        const what = orders.length > 1 ? `${orders[0]} 외 ${orders.length - 1}건` : orders[0];
        return this.finishJob('SHIPPING', `출고 완료 · ${what}이(가) ${dock} 트럭에 실렸어요.`, { parcels: shipped.length }, shipped.length);
      },
    );
  }

  // ------------------------------------------------------------------ helpers

  private begin(job: Job, carry: CarryKind): void {
    this.job = job;
    this.carry = carry;
    this.changed();
    this.emit({ type: 'started', job: job.type });
  }

  /** An action that belongs to the current job: ignored if the job was cancelled meanwhile. */
  private step(job: Job, label: string, anim: AnimName, duration: number, finish: () => Maybe<WorkResult>, minigame?: MiniGameSpec): WorkOutcome {
    return action(label, anim, duration, () => (this.job === job ? finish() : { message: '작업이 취소되어 반영하지 않았어요.', tone: 'warn' }), minigame);
  }

  /** Starting new work needs empty hands and a checked-in worker. */
  private start(label: string, anim: AnimName, duration: number, begin: () => Maybe<WorkResult>, minigame?: () => MiniGameSpec): WorkOutcome {
    if (!this.options.onDuty()) return warn('출근 체크 후 작업할 수 있어요. 직원 출입구 옆 출근 체크기에서 E를 누르세요.');
    if (this.job) return this.busy();
    return action(label, anim, duration, () => (this.job ? { message: '이미 다른 작업 중이에요.', tone: 'warn' } : begin()), minigame?.());
  }

  private busy(): WorkOutcome {
    const type = this.job?.type;
    return warn(`지금은 ${type ? PLAYER_JOB_LABEL[type] : ''} 작업 중이라 손이 비어 있지 않아요. 작업을 마치거나 PDA(F) › 작업 지시에서 취소하세요.`);
  }

  /** A wrong move on the job (wrong bay, dock, station…): told to the player and counted by the score. */
  private mistake(code: MistakeCode, message: string): WorkOutcome {
    if (this.job) this.emit({ type: 'mistake', code });
    return warn(message);
  }

  private finishJob(type: PlayerJobType, message: string, size: JobSize = {}, units = 1): WorkResult {
    const title = this.view()?.title ?? PLAYER_JOB_LABEL[type];
    this.job = null;
    this.carry = null;
    this.completed += units;
    this.changed();
    this.emit({ type: 'finished', job: type, size, title });
    return { message, tone: 'success', completed: type, xp: PLAYER_JOB_XP[type] * units };
  }

  /** Sends a confirmation; `accepted` runs only once the WMS took it. */
  private confirm(job: Job, command: WmsCommand, accepted: () => WorkResult): Maybe<WorkResult> {
    return andThen(this.port.report(taskOf(job), command), (refused) => (refused ? this.refused(job, refused) : accepted()));
  }

  /** A refused confirmation keeps the job (try again / elsewhere) unless the WMS no longer has it. */
  private refused(job: Job, refusal: Refusal): WorkResult {
    if (LOST_WORK.has(refusal.code) && this.job === job) return this.lose(job, `WMS: ${refusal.message} · 들고 있던 작업이 해제됐어요.`);
    return { message: `WMS 거절 · ${refusal.message}`, tone: 'warn' };
  }

  private lose(job: Job, message: string): WorkResult {
    if (this.job === job) {
      this.job = null;
      this.carry = null;
      this.changed();
      this.emit({ type: 'lost', job: job.type });
    }
    return { message, tone: 'warn' };
  }

  /** The truck trip an order belongs to (connected mode: one box to another center). */
  private transferOf(orderNumber: string) {
    return this.wms.getState().orders.find((o) => o.orderNumber === orderNumber)?.transfer;
  }

  /** Transfer boxes are full cartons already: check the label instead of choosing a box. */
  private packCheck(orderNumber: string): MiniGameSpec {
    const transfer = this.transferOf(orderNumber);
    return transfer ? this.specs.boxLabel(orderNumber, transfer.to) : this.specs.box(orderNumber);
  }

  /** Connected mode: no truck stands at the dock. */
  private noTruck(dock: string): boolean {
    const { docks } = this.wms.getState();
    return docks !== null && !docks[dock];
  }

  private name(sku: string): string {
    return this.wms.getState().products[sku]?.name ?? sku;
  }

  private changed(): void {
    this.listeners.forEach((l) => l());
  }

  private emit(event: WorkEvent): void {
    this.options.onEvent?.(event);
  }
}

function action(label: string, anim: AnimName, duration: number, finish: () => Maybe<WorkResult>, minigame?: MiniGameSpec): WorkOutcome {
  return { kind: 'action', label, anim, duration, finish, minigame };
}

function warn(message: string): WorkOutcome {
  return { kind: 'message', message, tone: 'warn' };
}

function info(message: string): WorkOutcome {
  return { kind: 'message', message, tone: 'info' };
}
