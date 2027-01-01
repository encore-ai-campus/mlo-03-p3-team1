# 가상 물류센터 실제 주문 처리 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 센터 운영 모드의 NPC와 플레이어가 실제 주문을 피킹·포장·출고하고, 그 결과를 실제 주문 상태에 반영한다.

**Architecture:** 화면 작업은 기존 가상 WMS(`localWms`)가 그대로 맡는다. 새 `LiveOrders`가 0.5초마다 화면의 주문 상태와 서버 상태를 비교해, 서버가 뒤처졌으면 다음 단계를 하나씩 기록한다. 서버가 확인하기 전에는 다음 단계의 토트·택배를 잠가 둔다.

**Tech Stack:** TypeScript, React 19, Zustand 5, Vitest 5 (새 라이브러리 없음)

**Spec:** `docs/superpowers/specs/2026-12-31-warehouse-live-orders-design.md`

## Global Constraints

- 백엔드 API, DB, Kafka를 바꾸지 않는다. 자유 플레이와 센터 간 이동의 기존 시험은 고치지 않고 통과해야 한다.
- 시작 버튼을 누르기 전에는 출고 작업 API를 한 번도 호출하지 않는다.
- 주기: 목록 10초, 맡기 연장 30초, 재전송 2→4→8→16→30초, 무진행 중지 600초, 출고 뒤 재고 확인 최대 60초.
- 택배 도크는 `OUT-03`, 주문 표시는 `ORD-<주문 번호>`. 주문은 한 번에 한 건만 처리한다.
- 고객 이름·주소를 화면에 표시하지 않는다.
- 개발과 화면 시험은 가짜 서버로만 한다. 로컬 백엔드(8000)에 연결하지 않는다.
- 코드 주석은 이 앱의 기존 방식대로 영어로, 화면 문구와 문서는 한국어로 쓴다.
- 명령은 `frontend/warehouse`에서 실행한다. 시험은 `npx vitest run <파일>`, 전체는 `npm test`, 빌드는 `npm run build`.

## 설계에서 구체화한 점

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 다시 로그인한 뒤 | 보내지 못한 기록이 있으면 그것부터, 없으면 `claim`부터 | 출고 기록의 응답만 유실됐을 때 `claim`을 먼저 부르면 끝난 주문을 놓친 것으로 오해하고 다음 주문까지 맡는다. 같은 기록을 다시 보내면 `changed: false`로 안전하게 확인된다 |
| 화면에서 지운 주문 | NPC의 작업을 즉시 중단하고, 같은 주문을 다시 올릴 때는 `ORD-2256327-2`처럼 새 번호를 쓴다 | 들고 있던 작업의 늦은 보고가 새 작업에 섞이지 않는다 |
| PR 1의 플레이어 | 실제 주문을 잡을 수 없다 | 직접 조작은 PR 2에서 연다. 안내 문구의 대기 수에도 넣지 않는다 |
| 맡은 시간이 끝난 `PICKING`·`PACKING` | 화면에서 지우고 알린다 | 서버가 이 상태의 주문은 다시 맡기지 않고 자동 작업자에게 넘긴다 |

## Review Focus

1. 주문을 맡은 직후 `처리 중지`를 누름 → 피킹을 시작하지 않아 고객이 계속 취소할 수 있다 (Task 4)
2. 출고 기록은 처리됐는데 응답만 유실됨 → 다시 보내 완료로 확인하고, 그동안 다른 주문을 맡지 않는다 (Task 4)
3. 피킹한 뒤 30초 재고 갱신이 옴 → 꺼낸 상품이 랙에 되살아나지 않는다 (Task 3)
4. 꺼낼 박스가 없는 센터 간 이동이 대기열 맨 앞에 있음 → 실제 주문이 막히지 않는다 (Task 2)
5. NPC가 토트를 든 채 주문이 화면에서 지워짐 → 수량과 대기열이 그대로이고 NPC는 다음 작업을 한다 (Task 2)

## 파일 구성

| 파일 (`frontend/warehouse`) | 역할 | Task |
| --- | --- | --- |
| `src/center/ledgerApi.ts` | 출고 작업 API 호출 | 1 |
| `src/center/fakeShipments.ts` (신규) | 서버 규칙을 흉내 낸 시험용 출고 서버 | 1 |
| `src/domain/types.ts`, `src/mock/localWms.ts` | 실제 주문의 상태·잠금·우선순위·되돌리기 | 2 |
| `src/mock/localTaskSource.ts`, `src/wms/playerPort.ts`, `src/game/npc/{types,NpcBrain}.ts`, `src/game/work/PlayerWork.ts` | 피킹 위치, 작업 중단, 담당 구분 | 2, 6 |
| `src/center/racking.ts`, `liveStock.ts` | 피킹한 수량을 랙에서 빼기 | 3 |
| `src/center/CenterOperations.ts`, `src/warehouse/DockTrucks.tsx` | `OUT-03` 택배 트럭 | 3 |
| `src/center/liveOrders.ts` (신규) | 맡기·연장·기록·오류 처리 | 4 |
| `src/center/index.ts`, `src/ui/center/OrderViews.tsx` (신규), `src/ui/hud/HUD.tsx`, `src/styles.css` | 연결과 `실제 주문` 카드 | 5, 6 |
| `tools/fake_api.mjs` (신규) | 화면 시험용 가짜 서버 | 5 |

---

# PR 1: NPC 자동 처리 (`feature/warehouse-live-orders`)

시작 전: 최신 `main`에서 브랜치를 만들고 `npm ci && npm test && npm run build`가 통과하는지 확인한다.

### Task 1: 출고 작업 API와 시험용 서버

**Files:** Modify `src/center/ledgerApi.ts` · Create `src/center/fakeShipments.ts` · Test `src/center/ledgerApi.test.ts`, `src/center/fakeShipments.test.ts`

**Interfaces — Produces:**

```ts
// ledgerApi.ts
export type ShipmentStatus = 'REQUESTED' | 'PICKING' | 'PICKED' | 'PACKING' | 'PACKED' | 'SHIPPED' | 'DELIVERED' | 'CANCELED';
export type ShipmentEvent = 'PICKING_STARTED' | 'PICKING_COMPLETED' | 'PACKING_STARTED' | 'PACKING_COMPLETED' | 'SHIPPING_COMPLETED';
export interface ShipmentItem { sku: string; name: string; quantity: number; lotCode: string | null; expiresOn: string | null }
export interface Shipment { id: number; orderId: number; status: ShipmentStatus; statusChangedAt: number /* epoch s */; items: ShipmentItem[] }
export interface ShipmentSettings { enabled: boolean; workerRunning: boolean; waitMinutes: number }
export interface ShipmentApi {
  shipments(centerId: string): Promise<Shipment[]>;              // GET  /admin/shipments?warehouse_id=DC-01&limit=200
  claimShipment(centerId: string): Promise<Shipment | null>;     // POST /admin/shipments/claim
  recordShipment(id: number, event: ShipmentEvent): Promise<{ status: ShipmentStatus; changed: boolean }>; // POST /admin/shipments/{id}/events
  shipmentSettings(): Promise<ShipmentSettings>;                 // GET  /admin/shipments/settings (minutes.wait)
}
// LedgerApi implements ShipmentApi. LedgerError의 세 번째 인자: readonly code: string | null = null (응답의 error.code)

// fakeShipments.ts
export class FakeShipments implements ShipmentApi {
  constructor(now: () => number, waitMinutes?: number /* 10 */);
  readonly calls: string[];                 // 'list' | 'claim' | 'PICKING_STARTED' ...
  readonly recorded: ShipmentEvent[];       // changed: true였던 기록만
  before: (call: string) => void;           // 처리 전에 던지면 요청 실패
  after: (call: string) => void;            // 처리 후에 던지면 응답 유실
  add(orderId: number, items: ShipmentItem[], status?: ShipmentStatus): Shipment;
  status(id: number): ShipmentStatus;
  cancel(id: number): void;
  expire(id: number): void;                 // 맡은 시간을 끝낸다
}
```

`FakeShipments`는 `backend/common/shipment/workflow.py`의 `claim`·`advance`와 같은 순서로 판단한다: 취소 → 이미 처리(`changed: false`) → 단계 순서 → 맡은 사람. 맡기는 120초이며, 새로 맡을 수 있는 상태는 대기 시간이 지난 `REQUESTED`와 `PICKED`, `PACKED`뿐이다.

- [ ] **Step 1: 실패하는 시험 작성**

```ts
it('claims nothing without an error when no order waits', async () => {
  const none = api(() => reply(200, { success: true, data: null }));
  expect(await none.api.claimShipment('DC-01')).toBeNull();
  expect(none.session.confirm).toHaveBeenCalledOnce();
  expect(JSON.parse(none.calls[0].init.body as string)).toEqual({ warehouse_id: 'DC-01' });
});
it('keeps the server code of a refusal', async () => {
  const gone = api(() => reply(409, { success: false, error: { code: 'SHIPMENT_CANCELED', message: '취소된 출고 작업입니다.' } }));
  expect(await failure(gone.api.recordShipment(5, 'PICKING_STARTED'))).toMatchObject({ code: 'SHIPMENT_CANCELED', uncertain: false });
  expect(gone.calls[0].url).toBe('/api/v1/admin/shipments/5/events');
});
```

  추가로 확인할 것: 다른 API는 `data: null`이면 지금처럼 `uncertain: true` 오류. `shipments()`가 `status_changed_at: '2027-01-01T00:00:00Z'`를 `1798761600`으로, 상품 이름이 `null`이면 `상품 <번호>`로 바꾼다. 가짜 서버는 같은 기록 반복에 `changed: false`, 건너뛴 단계에 `SHIPMENT_STEP_INVALID`, 만료 뒤 기록에 `SHIPMENT_NOT_CLAIMED`, 만료된 `PICKING`은 맡기지 않음.
- [ ] **Step 2:** `npx vitest run src/center/ledgerApi.test.ts src/center/fakeShipments.test.ts` → 함수가 없어 실패
- [ ] **Step 3: 구현.** `claimShipment`과 `recordShipment`은 보내기 전에 `session.confirm()`을 부른다. `data: null` 허용은 `claimShipment`에만 적용한다.
- [ ] **Step 4:** 같은 명령 → 통과
- [ ] **Step 5:** `git commit -m "[feat] 가상 물류센터 출고 작업 API 연결"`

### Task 2: 가상 WMS에서 실제 주문 처리

**Files:** Modify `src/domain/types.ts`, `src/mock/localWms.ts`, `src/mock/localTaskSource.ts`, `src/wms/playerPort.ts`, `src/game/npc/types.ts`, `src/game/npc/NpcBrain.ts`, `src/game/work/PlayerWork.ts` · Test `src/mock/shipmentOrders.test.ts` (신규)

**Interfaces — Produces:**

```ts
// types.ts
Order.shipment?: { id: number; dock: string };
OrderItem.lot?: { code: string; expiresOn: string | null };
// localWms.ts
export type Worker = 'npc' | 'player';
QueueEntry.held?: boolean;                                   // 서버 확인 전이라 집을 수 없음
state.shipmentWorker: Worker;                                // 기본 'npc'
state.shipmentPicks: Record<string, Record<string, number>>; // 주문 → 상품 → 화면에서 꺼낸 수량
attachShipment(order: Order, status: 'PENDING' | 'PICKED' | 'PACKED'): void;
openStage(orderNumber: string): void;                        // held 해제
dropOrder(orderNumber: string): void;                        // 주문·대기열·picks에서 모두 제거, orderCursor 보정
reserveOrder(npc: string, by?: Worker); reservePackTote(npc: string, by?: Worker); reserveParcel(npc: string, dock?: string, by?: Worker); // by 기본 'npc'
export function openTo(state: LocalWmsState, orderNumber: string, by: Worker): boolean; // 실제 주문이 아니거나 shipmentWorker === by
// localTaskSource.ts
shipmentSlot(sku: string, quantity: number): SlotDef;
// npc/types.ts
TaskPlan.canceled?: () => boolean;
```

**규칙**
- 세 예약 함수는 `openTo`이고 `held`가 아닌 것 중 실제 주문을 먼저 고른다. `reserveOrder`는 고른 주문을 `orderCursor` 자리로 옮긴 뒤 예약한다.
- 실제 주문의 `PICKING_COMPLETED`·`PACKING_COMPLETED`가 만드는 대기열 항목은 `held: true`다. `attachShipment`이 만드는 항목은 이미 서버가 확인했으므로 `held`가 아니며, `PICKED`·`PACKED`로 올리면 `shipmentPicks`를 전체 수량으로 채운다.
- 실제 주문의 `PICK_CONFIRMED`는 그 위치의 상품이 같을 때만 랙 수량을 줄이고, 위치가 비었어도 상태와 `shipmentPicks`(요청 수량 그대로)는 기록한다.
- `releaseOrder`: 실제 주문이 `ALLOCATED`·`PICKING`이면 `PENDING`으로 되돌리고 `shipmentPicks`를 지운다.
- `apply`: 주문 번호가 있는 명령인데 `orders`에 없는 주문이면 아무것도 바꾸지 않는다.
- 실제 주문의 NPC 포장·출고 계획은 `release`에서 `returnPackTote`·`returnParcel`을 부른다. 실제 주문의 모든 계획은 `canceled`를 가지며, `NpcBrain.tick`이 이를 먼저 확인해 `abortPlan()`한다.
- `shipmentSlot`: 이동 박스에 약속된 수량(`boxAllocations`)을 뺀 수량 기준. 피킹 선반 → 보관 랙 1~2층 → 3층 이상에서 충분한 곳, 같은 순위면 수량이 많은 곳. 없으면 가장 많이 있는 곳, 그것도 없으면 `SLOTS`의 첫 `PICK` 위치.
- `PlayerWork`의 대기 수(`PICK_CART`, `PACK_IN`, `SHIPPING_DOCK`)는 `openTo(…, 'player')`이고 `held`가 아닌 것만 센다. `LocalPlayerPort`는 `'player'`로 예약한다.

- [ ] **Step 1: 실패하는 시험 작성** (`center.test.ts`의 `openCenter`처럼 NPC와 시계를 묶은 도우미 사용, `L`은 2개짜리 실제 주문)

```ts
it('holds the tote and the parcel until the server confirmed the step', () => {
  attach('PENDING'); pick(L);
  expect(wms().reservePackTote('N')).toBeNull();
  wms().openStage(L);
  expect(wms().reservePackTote('N')?.orderNumber).toBe(L);
  pack(L);
  expect(wms().reserveParcel('N')).toBeNull();
  wms().openStage(L);
  expect(wms().reserveParcel('N')).toMatchObject({ orderNumber: L, dock: 'OUT-03' });
});
it('is not blocked by a transfer box that cannot be picked', () => {
  addTransferWithoutStock(); attach('PENDING');
  expect(wms().reserveOrder('N')?.orderNumber).toBe(L);
});
it('starts the step again when a worker gives up', () => {
  attach('PENDING'); wms().reserveOrder('N'); confirmPick(L);
  wms().releaseOrder(L);
  expect(wms().orderStatus[L]).toBe('PENDING');
  expect(wms().shipmentPicks[L]).toBeUndefined();
  expect(wms().reserveOrder('N')?.orderNumber).toBe(L);
});
it('ignores late reports of an order that was taken off the floor', () => {
  attach('PICKED'); run(until(() => packerCarries('tote')));
  const before = snapshot(); // inventory, packQueue, shipQueue, counters
  wms().dropOrder(L); run(60);
  expect(snapshot()).toEqual({ ...before, packQueue: [] });
  attach('PICKED', `${L}-2`); wms().openStage(`${L}-2`);
  run(until(() => wms().orderStatus[`${L}-2`] === 'PACKED'));
});
```

  추가로 확인할 것: 재고가 없는 상품도 `BACKORDER` 없이 피킹되고 다른 상품의 수량이 줄지 않음. 토트를 든 NPC가 길이 막혀 포기하면 `packQueue`로 돌아옴. `shipmentWorker: 'npc'`에서 플레이어의 세 `claim`이 거절되고 대기 수가 0. `shipmentSlot` 우선순위 3가지. `dropOrder`가 커서 앞·뒤 주문을 지워도 다음 이동 주문이 빠지지 않음. 저장 후 복원하면 실제 주문이 남지 않음.
- [ ] **Step 2:** `npx vitest run src/mock/shipmentOrders.test.ts` → 실패
- [ ] **Step 3: 구현**
- [ ] **Step 4:** `npm test` → 기존 시험을 고치지 않고 모두 통과
- [ ] **Step 5:** `git commit -m "[feat] 가상 WMS에 실제 주문 작업 추가"`

### Task 3: 랙 표시 수량과 택배 트럭

**Files:** Modify `src/center/racking.ts`, `src/center/liveStock.ts`, `src/center/CenterOperations.ts`, `src/warehouse/DockTrucks.tsx` · Test `racking.test.ts`, `liveStock.test.ts`, `center.test.ts`에 추가

**Interfaces — Consumes:** `shipmentPicks` (Task 2) · **Produces:**

```ts
rackTargets(skus, ledger, centerId, transfers, wms, picked: Record<string, number> = {}): Map<string, number>; // 상품별로 picked를 뺌
LiveStock.shipped(lines: LedgerLine[]): void;       // 출고 확정. dropOrder 직전에 부른다
CenterOperations.setParcelTruck(wanted: boolean): void;
CenterOperations.parcelTruckReady(): boolean;       // OUT-03에 정차 완료
DockedTruck.transfer: Transfer | null;              // 택배 트럭은 null. truckOf()는 계속 Transfer가 있는 값을 돌려준다
```

- `LiveStock.placeStock`은 `shipmentPicks` 합계와 출고 확정 후 대기분을 더해 `picked`로 넘긴다. 대기분은 상품별로 확정 당시 서버 수량과 시각을 기억하고, 이후 조회한 수량이 `당시 수량 - 출고 수량` 이하이거나 60초가 지나면 지운다.
- `setParcelTruck(true)`부터 `OUT-03`은 새 이동에 배정하지 않는다. 다른 트럭이 쓰고 있으면 떠난 뒤 들어온다. 도착·출발 시간은 기존 `TRUCK_ARRIVE`·`TRUCK_LEAVE`, 정차 중 `docks['OUT-03']`은 `'PARCEL'`이다.

- [ ] **Step 1: 실패하는 시험 작성**

```ts
it('does not put picked units back on the racks when the ledger is read again', async () => {
  attachAndPick(SKU, 3);                       // 서버 수량은 그대로 200
  await c.live.sync(); expect(c.units(SKU)).toBe(197);
  c.live.shipped([{ sku: SKU, quantity: 3 }]); c.wms.getState().dropOrder(L);
  await c.live.sync(); expect(c.units(SKU)).toBe(197);  // 아직 차감 전
  w.ledger.stockOf['DC-01'][SKU] = 197;
  await c.live.sync(); expect(c.units(SKU)).toBe(197);  // 두 번 빼지 않음
});
it('parks the parcel truck at OUT-03 and keeps transfers off that dock', () => {
  c.ops.setParcelTruck(true); c.ops.tick();
  expect(c.ops.parcelTruckReady()).toBe(false);
  net.clock.t += TRUCK_ARRIVE; c.ops.tick();
  expect(c.ops.parcelTruckReady()).toBe(true);
  expect(c.wms.getState().docks).toEqual({ 'OUT-03': 'PARCEL' });
  for (let i = 0; i < 3; i += 1) c.ops.requestOutbound('DC-02', [{ sku: SKU, boxes: 1 }]);
  expect(net.link.list().map((t) => t.outDock)).toEqual(['OUT-01', 'OUT-02', null]);
});
```

  추가로 확인할 것: 서버 수량이 줄지 않아도 60초 뒤에는 서버 수량(200)을 표시. `OUT-03`에 이동 트럭이 있으면 `TRUCK_LEAVE`가 끝난 뒤 진입. `setParcelTruck(false)` 뒤 떠나고 나면 `OUT-03`을 이동이 다시 쓸 수 있음.
- [ ] **Step 2:** `npx vitest run src/center` → 새 시험만 실패
- [ ] **Step 3: 구현** (`DockTrucks`의 `readUnloading`은 `transfer`가 있는 트럭만 센다)
- [ ] **Step 4:** `npm test && npm run build` → 통과
- [ ] **Step 5:** `git commit -m "[feat] 실제 주문의 랙 수량 표시와 택배 트럭 추가"`

### Task 4: 맡기·기록·오류 처리 (`LiveOrders`)

**Files:** Create `src/center/liveOrders.ts` · Test `src/center/liveOrders.test.ts`

**Interfaces — Consumes:** `ShipmentApi`, `FakeShipments`, `attachShipment`·`openStage`·`dropOrder`, `shipped`, `setParcelTruck`·`parcelTruckReady` · **Produces:**

```ts
export interface LiveOrdersState {
  on: boolean;
  stopping: boolean;
  current: { shipment: Shipment; orderNumber: string | null /* null: 아직 피킹 시작 확인 전 */ } | null;
  /** 화면이 서버보다 앞서 있어 확인을 기다림 */
  confirming: boolean;
  waiting: number;          // 목록의 REQUESTED 중 지금 주문을 뺀 수
  nextAt: number | null;    // 가장 이른 statusChangedAt + waitMinutes * 60
  notice: string | null;
}
export interface LiveOrdersHooks {
  show(sku: string): void; shipped(lines: LedgerLine[]): void;
  setParcelTruck(wanted: boolean): void; parcelTruckReady(): boolean;
  signedIn(): boolean; notify(message: string, tone: 'info' | 'success' | 'warn'): void;
}
export class LiveOrders {
  readonly store: StoreApi<LiveOrdersState>;
  constructor(centerId: string, api: ShipmentApi, wms: LocalWms, hooks: LiveOrdersHooks, now?: () => number);
  start(): void;            // 중지 예약 중이면 예약만 취소
  stop(): void;
  tick(): Promise<void>;    // 앞선 tick이 끝나지 않았으면 바로 끝난다. 한 번에 요청은 최대 1개
}
```

**`tick`의 판단 순서** (위에서 처음 해당하는 것 하나만 실행)

1. 꺼져 있고 `current`가 없음 → `setParcelTruck(false)`만 하고 끝. 그 외에는 `setParcelTruck(true)`
2. `signedIn()`이 아님 → 요청하지 않는다. 다시 로그인하면 연장 시각을 지금으로, 무진행 시각을 처음으로 되돌린다
3. 중지 예약 중이고 `current`가 `REQUESTED`이며 `PICKING_STARTED`를 보낸 적이 없음 → `current`를 버리고 끈다
4. 화면 상태와 서버 상태가 600초 동안 그대로 → 주문을 지우고 끈 뒤 이유를 알린다
5. 보낼 기록이 있음 → 재전송 시각이 됐으면 보낸다. **기다리는 동안 6번과 8번은 건너뛰어 `claim`을 부르지 않는다**
6. `current`가 있고 마지막 맡기·기록 성공부터 30초 지남 → `claim`
7. 목록을 읽은 지 10초 지남 → 목록(처음과 60초마다는 설정도) 읽기
8. `current`가 없고, 중지 예약이 아니고, 트럭이 정차했고, 이번 목록에 주문이 있음 → `claim` (목록 한 번에 한 번만)

보낼 기록은 `REQUESTED → PICKING → PICKED → PACKING → PACKED → SHIPPED`에서 서버 상태의 바로 다음 단계다. 화면 상태는 `PENDING`·`ALLOCATED`·`PICKING`을 `PICKING`으로 보고, 서버 상태보다 앞설 때만 보낸다. 중지 예약 중에는 `current`가 끝나면 끈다.

| 결과 | 처리 |
| --- | --- |
| `PICKING_STARTED` 성공 | 상품을 `show`하고 LOT를 `OrderItem.lot`에 담아 `attachShipment(…, 'PENDING')` |
| `PICKING_COMPLETED`·`PACKING_COMPLETED` 성공 | `openStage` |
| `SHIPPING_COMPLETED` 성공 | `shipped` → `dropOrder` → 완료 알림 → `current` 비움 |
| `claim`이 같은 주문 | 서버 상태가 화면보다 앞서면 `dropOrder` 후 그 상태로 다시 올림, 아니면 서버 상태만 갱신 |
| `claim`이 다른 주문·없음 | 지우고 `맡은 시간이 지나 자동 작업자가 이어받아요.` 알림. 다른 주문이면 그것을 새로 시작(중지 예약 중이면 버림) |
| 결과 불명(`uncertain`) | 간격을 늘려 재전송, `서버 응답을 기다리고 있어요.` |
| `SHIPMENT_NOT_CLAIMED`, `SHIPMENT_STEP_INVALID` | 바로 `claim` |
| `SHIPMENT_CANCELED` | 지우고 `취소된 주문이에요.` 알림 |
| 로그인 거절(호출 뒤 `signedIn()`이 아님) | 2번으로 |
| 그 밖의 거절 | 지우고 끈 뒤 서버 메시지를 알림 |

처음 맡은 주문은 설계 5장의 `이어받기` 표대로 시작한다: `PICKING`→`'PENDING'`, `PICKED`·`PACKING`→`'PICKED'`, `PACKED`→`'PACKED'`. 기록 응답의 상태가 보낸 단계보다 더 앞서 있으면 `claim`이 같은 주문을 돌려준 경우처럼 맞춘다. 설정에서 `workerRunning`이나 `enabled`가 꺼져 있으면 각각 `자동 작업자가 멈춰 있어 배송 완료가 기록되지 않아요.`, `출고 작업이 꺼져 있어 새 주문이 들어오지 않아요.`를 `notice`에 표시한다.

- [ ] **Step 1: 실패하는 시험 작성** (NPC·시계·`FakeShipments`를 묶은 `world()`. `run`은 0.1초씩 진행하며 0.5초마다 `await live.tick()`)

```ts
const ALL = ['PICKING_STARTED', 'PICKING_COMPLETED', 'PACKING_STARTED', 'PACKING_COMPLETED', 'SHIPPING_COMPLETED'];

it('sends nothing until it is started', async () => { await w.run(120); expect(w.server.calls).toEqual([]); });
it('ships a real order with the crew, one step at a time', async () => {
  w.live.start(); await w.run(900, () => w.server.status(id) === 'SHIPPED');
  expect(w.server.recorded).toEqual(ALL);
  await w.run(1); expect(w.live.store.getState().current).toBeNull();
});
it('confirms a shipped order whose answer was lost, without taking another one', async () => {
  w.server.add(2, items); loseAnswerOnce('SHIPPING_COMPLETED');
  w.live.start(); await w.run(900, () => w.shipped.length === 1);
  const calls = w.server.calls.filter((c) => c !== 'list');
  const sent = calls.slice(calls.indexOf('SHIPPING_COMPLETED'));
  expect(sent.slice(0, 2)).toEqual(['SHIPPING_COMPLETED', 'SHIPPING_COMPLETED']);
  expect(w.server.recorded).toEqual(ALL);
});
it('does not start picking when stopped right after the claim', async () => {
  w.live.start(); await w.run(60, () => w.live.store.getState().current !== null);
  w.live.stop(); await w.run(5);
  expect(w.server.recorded).toEqual([]);
  expect(w.live.store.getState()).toMatchObject({ on: false, current: null });
});
```

  같은 방식으로 각각 한 시험씩: 요청 실패 뒤 2·4·8·16·30·30초 간격 재전송 · 피킹 시작 전 고객 취소 후 다음 주문 진행 · `PICKING`·`PICKED`·`PACKING`·`PACKED`에서 이어받아 남은 기록만 전송 · 포장 중 만료된 뒤 화면에서 지워지고 다음 주문 진행 · NPC가 없을 때 600초 뒤 꺼지고 이후 요청 0건 · 로그인이 끊긴 동안 요청 0건이고 다시 로그인하면 이어서 완료 · 중지하면 진행 중인 한 건만 끝냄 · 응답이 늦어도 동시에 보내는 요청은 1개 · 앞 기록이 실패하는 동안 `reservePackTote`가 `null`.
- [ ] **Step 2:** `npx vitest run src/center/liveOrders.test.ts` → 실패
- [ ] **Step 3: 구현**
- [ ] **Step 4:** `npm test` → 통과. 기본 NPC 6명으로 한 건을 처리하는 시뮬레이션 시간을 출력해 적어 둔다
- [ ] **Step 5:** `git commit -m "[feat] 실제 주문 맡기와 단계 기록 추가"`

### Task 5: 연결, `실제 주문` 카드, 가짜 서버, 문서

**Files:** Modify `src/center/index.ts`, `src/debug/debugBridge.ts`, `src/ui/hud/HUD.tsx`, `src/styles.css`, `package.json`, `README.md`, 루트 `README.md`, 설계 문서 · Create `src/ui/center/OrderViews.tsx`, `tools/fake_api.mjs`

**Interfaces — Consumes:** `LiveOrders` · **Produces:** `getLiveOrders(): LiveOrders | null`, `<OrderCard />`, `npm run fake-api`

- `startCenter`에서 `LiveOrders`를 만들고 기존 500ms 주기에서 `void orders.tick()`을 부른다. 알림은 기존 `CenterOperations`의 `notify`와 같은 함수를 쓴다.
- 카드는 센터 카드 아래에 두고 설계 4장의 문구와 배치를 따른다. PR 1에서는 `담당` 줄을 표시하지 않는다.

| 상태 | 카드 표시 |
| --- | --- |
| 꺼짐 | `[실제 주문 처리 시작]` |
| 주문 없음 | `대기 N건 · 다음 주문 m:ss 후 시작`, 없으면 `기다리는 주문이 없어요.` |
| 처리 중 | `주문 2256327 · 상품 2종 3개`, `피킹 ✔ → 포장 ● → 출고 ○`, 상차 뒤 확인 전이면 `출고 확정 중` |
| 트럭 대기 | `택배 트럭을 기다리고 있어요.` |
| 중지 예약 | `이 주문까지만 처리하고 멈춰요.` |

- 시작할 때 `window.confirm`으로 설계 4장의 확인 문구를 그대로 보여 준다.
- `tools/fake_api.mjs`는 `node:http`로 `127.0.0.1:8100`만 연다. 앱의 TypeScript는 Node가 바로 읽지 못하므로 Vite `createServer`(`middlewareMode`)의 `environments.ssr.runner.import('/src/center/fakeShipments.ts')`로 불러온다. `FakeShipments`(대기 시간 0분)와 고정 재고로 `/admin/auth/session`, 재고, 이력, 상품, 출고 작업 API에 답하고, 15초마다 주문을 하나 추가한다(최대 5건). DB에 연결하지 않는다.

- [ ] **Step 1:** 연결과 카드, 가짜 서버를 구현하고 `npm test && npm run build` 통과
- [ ] **Step 2: 화면 시험.** `npm run fake-api`와 `OMNI_DEV_API_PORT=8100 npm run dev -- --port 5175`를 실행하고 `http://localhost:5175/?center=DC-01`에서 확인한다
  - 시작 전 1분 동안 출고 작업 요청이 0건
  - 시작 → 택배 트럭 진입 → NPC가 피킹·포장·상차 → 카드의 단계가 바뀌고 다음 주문으로 넘어감
  - 포장 중 새로고침 → 꺼진 상태로 열리고, 다시 시작하면 포장부터 이어감
  - `처리 중지` → 한 건을 끝낸 뒤 트럭이 떠남
  - 가짜 서버를 껐다 켜기 → `서버 응답을 기다리고 있어요.` 뒤 이어감
  - 자유 플레이(`/`)에는 카드가 없음
- [ ] **Step 3: 문서.** 루트 `README.md` `2-6`의 센터 운영 행에 `OrderViews`와 API 4개를 추가하고, 출고 작업 API의 `아직 연결된 화면은 없습니다`를 가상 물류센터로 바꾼다. 앱 `README.md`에는 사용 방법, 가짜 서버, 자동 작업자와 나누는 방법(설계 8장)을, 설계 문서 12장에는 Task 4에서 잰 시간을 적는다
- [ ] **Step 4:** `git commit -m "[feat] 실제 주문 카드와 화면 시험용 서버 추가"`
- [ ] **Step 5: PR 1 등록.** 라벨 `🖥️ Frontend`, `🏭 Warehouse`. **머지하면 바로 배포되므로** PR에 적고, 리뷰 승인과 별도로 배포 승인을 받는다

---

# PR 2: 직접 처리와 LOT 표시 (`feature/warehouse-live-orders-player`)

PR 1이 머지·배포된 뒤 최신 `main`에서 시작한다.

### Task 6: `내가 직접`과 LOT

**Files:** Modify `src/wms/playerPort.ts`, `src/game/work/PlayerWork.ts`, `src/center/liveOrders.ts`, `src/mock/localWms.ts`, `src/ui/center/OrderViews.tsx`, `README.md`, 루트 `README.md` · Test `src/game/work/PlayerWork.test.ts`, `src/center/liveOrders.test.ts`에 추가

**Interfaces — Consumes:** `shipmentWorker`, `shipmentSlot`, `OrderItem.lot` · **Produces:** `setShipmentWorker(by: Worker): void` (WMS), `PickingUnit.lines[].lot?: OrderItem['lot']`, `PickLine.lot?: OrderItem['lot']`

- 카드에 `담당 [직원 자동] [내가 직접]`을 추가한다. 바꿔도 이미 잡은 작업은 잡은 쪽이 그 단계까지 끝낸다.
- `claimPicking`은 실제 주문이면 `shipmentSlot`으로 줄마다 위치를 정한다. `RACK_BAY`에서도 실제 주문을 피킹할 수 있게 하며, 미니게임은 낱개 피킹(`specs.pick`)을 쓴다.
- 피킹 목록은 `<위치> · <상품> 2개 · LOT <코드> · 유통기한 2027-08-31`로 표시하고, LOT나 유통기한이 없으면 그 부분만 뺀다. LOT가 나뉜 상품은 줄도 나뉜다.
- 실제 주문의 피킹을 취소하면 `<주문>을(를) 주문 대기열로 되돌렸어요.`를 보여 주고 `PICK_EXCEPTION` 안내를 하지 않는다.
- `LocalPlayerPort.report`는 화면에서 지워진 주문이면 `{ code: 'TASK_NOT_ACTIVE', message: '더 이상 맡고 있지 않은 주문이에요.' }`를 돌려준다. 기존 처리에 따라 손에 든 작업이 풀린다.

- [ ] **Step 1: 실패하는 시험 작성**

```ts
it('lets the player ship a real order while the crew leaves it alone', async () => {
  setShipmentWorker('player'); w.live.start();
  await w.run(120, () => attached()); await w.run(60);
  expect(w.server.recorded).toEqual(['PICKING_STARTED']);      // NPC는 건드리지 않음
  await playerPicksPacksAndShips();
  expect(w.server.recorded).toEqual(ALL);
});
it('hands the remaining steps to the crew', async () => {
  setShipmentWorker('player'); await playerPicks();
  setShipmentWorker('npc'); await w.run(900, () => w.server.status(id) === 'SHIPPED');
  expect(w.server.recorded).toEqual(ALL);
});
it('takes the work out of the hands when the order is gone', () => {
  playerHoldsTote(); wms().dropOrder(L);
  expect(finishPacking()).toMatchObject({ tone: 'warn' });
  expect(work.jobType).toBeNull(); expect(wms().shipQueue).toEqual([]);
});
```

  추가로 확인할 것: 보관 랙에 있는 상품도 직접 피킹됨. 일부 피킹 후 취소하면 `PENDING`이 되고 다시 처음부터 피킹됨. LOT 두 개로 나뉜 상품이 두 줄로 표시됨. `내가 직접`에서도 NPC는 센터 간 이동을 계속함.
- [ ] **Step 2:** `npx vitest run src/game/work src/center` → 새 시험만 실패
- [ ] **Step 3: 구현**
- [ ] **Step 4:** `npm test && npm run build` 통과. 가짜 서버 화면에서 직접 한 건 출고, 포장 전 담당 전환, LOT 표시를 확인
- [ ] **Step 5:** 문서에 직접 처리 방법을 추가하고 `git commit -m "[feat] 실제 주문 직접 처리와 LOT 표시 추가"` → PR 2 등록 (라벨·배포 승인은 PR 1과 같음)

---

# 운영 시험 (PR 2 배포 뒤, 단계마다 승인)

- [ ] 시험 전 기록: DC-01의 `PICKING` 인원 저장값(`warehouse_workforce`), 대기 시간, 시험 상품의 LOT 재고
- [ ] 승인 후 DC-01의 `PICKING` 인원을 0명으로 변경 (필요하면 대기 시간 1분)
- [ ] 우편번호 `17391`로 시험 주문 2건 → 1건은 `직원 자동`, 1건은 `내가 직접`
- [ ] 주문마다 확인: 고객 화면 단계 `출고`, 이벤트 6개(주문 생성 포함), LOT 차감 1회
- [ ] 인원과 대기 시간을 기록한 값으로 되돌리고 자동 작업자가 새 주문을 처리하는지 확인

문제가 생기면 `처리 중지`를 누르거나 화면을 닫고 인원을 되돌린다.
