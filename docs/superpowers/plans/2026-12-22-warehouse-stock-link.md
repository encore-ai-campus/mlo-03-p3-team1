# 가상 물류센터 실재고 연동 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 센터 운영 모드의 재고를 원장과 양방향으로 연동한다.
**Architecture:** API 호출(`ledgerApi.ts`), 랙 배치 계산(`racking.ts`, 순수 함수), 동기화와 요청(`liveStock.ts`)을 나누고 기존 `CenterOperations`는 바꾸지 않는다.
**Tech Stack:** React 19, zustand, vitest. 새 라이브러리 없음.
**Spec:** `docs/superpowers/specs/2026-12-22-warehouse-stock-link-design.md`

## Global Constraints
- 1박스 = 20개, 진열 30종, 동기화 30초, 이력 50건.
- 키는 저장소·로그·스토어에 남기지 않는다. 테스트는 공유 DB에 쓰지 않는다.

## Review Focus
- 등록 요청 중 시작된 동기화의 오래된 응답 → 버린다.
- 등록 응답 유실(타임아웃·5xx) → 재시도 없이 이력 확인 안내, 트럭을 만들지 않는다.
- 새로고침 시 운송·적치 중인 박스 → 두 번 세지 않는다.
- 온라인 주문으로 원장이 줄어도 → 출고 약속한 박스는 온전히 피킹된다.
- 연속 클릭 → 한 번만 반영한다.

### Task 1: API와 랙 계산
- [ ] `center/ledgerApi.ts`: `LedgerApi.stock/movements/catalog/receive/transfer`, `LedgerError.uncertain`
- [ ] `center/racking.ts`: `rackTargets(...)`, `stockRacks(inventory, targets, promised)`
- [ ] 테스트: `center/ledgerApi.test.ts`, `center/racking.test.ts`

### Task 2: 동기화와 등록
- [ ] `center/liveStock.ts`: `LiveStock.start/sync/show/requestInbound/requestOutbound`
- [ ] `center/index.ts`, `bootstrap.ts` 연결, 저장 키 v2
- [ ] 테스트: `center/liveStock.test.ts` (Review Focus 다섯 가지)

### Task 3: 화면·프록시·문서
- [ ] 시작 화면 키 입력, 센터 카드, 입고·출고, `센터 재고`, `입출고 이력`
- [ ] Vite `/api/v1/` 프록시, README 2-6 명세와 실행 방법
- [ ] 테스트·타입 검사·빌드, 임시 DB 백엔드로 브라우저 확인
