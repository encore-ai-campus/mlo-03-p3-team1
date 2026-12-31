# 주문 이벤트 Kafka 구성

주문이 접수되면 `ORDER_PLACED` 이벤트를 Kafka로 보낸다. 이 폴더의 JSON은 예시이며, 운영에는 승인을 받은 뒤 등록한다. 2026-12-31에 운영 DB 테이블, 토픽 2개, 커넥터를 모두 준비했다. **이벤트를 저장하는 백엔드는 아직 배포하지 않아 메시지가 없다.**

```text
주문 저장 + shop_outbox 저장 (한 트랜잭션) → event_shop_order_source → event_shop_order
```

- **소비자:** 아직 없다. 물류 소비자가 이 이벤트로 출고 작업을 만드는 것은 2단계에서 진행한다. 토픽의 메시지는 30일 뒤 사라지고 원본은 `shop_outbox`에 남는다.
- **`event_logistics_shipment`와의 차이:** 그 토픽의 `ORDER_CREATED`는 출고 작업이 만들어졌다는 이벤트다. 이 토픽은 고객의 주문이 접수됐다는 이벤트이며 출고 작업 스위치와 관계없이 발행된다.
- **Outbox를 따로 둔 이유:** 출고용 커넥터는 `logistics_outbox`의 모든 행을 `event_logistics_*`로 보낸다. 주문은 `shop` 영역이라 테이블과 커넥터를 나눴다.
- **개인정보:** 이름·주소·연락처는 넣지 않는다. `user_id`는 들어 있고 회원이 탈퇴해도 남는다.

본문은 [설계 문서](../../../docs/superpowers/specs/2026-12-31-order-event-outbox-design.md#4-이벤트)를 참고한다.

## 등록 순서

각 단계는 승인을 받고 진행한다. REST 접속과 자격 증명 참조는 [운영 문서](../README.md#ssh-점검과-자격-증명)를 따른다.

1. 운영 DB에 `backend/sql/modules/shop_outbox.sql`을 적용한다. **백엔드를 먼저 배포하면 모든 주문이 실패한다.**
2. 토픽을 만들고 `--describe`로 확인한다. 자동 생성이 꺼진 브로커에서는 내부 토픽도 직접 만든다.

   | 토픽 | 파티션 | 복제 | 보관 |
   | --- | --- | --- | --- |
   | `event_shop_order` | 3 | 1 | 30일 (`retention.ms=2592000000`) |
   | `__debezium-heartbeat.order_event` | 1 | 1 | 브로커 기본값 |

3. 모든 커넥터의 상태를 백업하고, `<unique_server_id_order_event>`에 MariaDB와 다른 Source가 쓰지 않는 번호를 넣는다. 공용 Source는 `184054`, 출고 이벤트 Source는 `184055`, 이 Source는 `184056`을 쓴다.
4. `PUT /connector-plugins/<클래스>/config/validate`로 검사한 뒤 등록한다. 새 커넥터와 기존 커넥터가 모두 `RUNNING`인지 확인한다.
5. 주문(8004)과 통합 앱(8000)을 배포한다.
6. 시험 주문을 하고 `shop_outbox`의 `payload`와 토픽의 메시지가 같은지 비교한다. 배포 완료 시각(UTC)을 넣은 아래 조회는 0건이어야 한다.

```sql
SELECT o.order_id FROM orders o
LEFT JOIN shop_outbox e
  ON e.aggregatetype='order' AND e.aggregateid=CAST(o.order_id AS CHAR) COLLATE utf8mb4_general_ci AND e.type='ORDER_PLACED'
WHERE o.created_at >= :deployed_at AND e.id IS NULL;
```

## 문제가 생겼을 때

| 상황 | 동작과 조치 |
| --- | --- |
| Kafka나 Connect가 멈춤 | 주문은 정상 처리되고 이벤트는 테이블에 쌓인다. 복구하면 이어서 발행한다 |
| binlog 보관 기간(10일)보다 오래 멈춤 | 이어서 읽지 못하고, 재시작만으로는 스냅샷을 다시 뜨지 않는다. 2단계에서 `snapshot.mode`를 `when_needed`로 바꿔 자동으로 다시 보내게 한다(로컬 재현 후 적용) |
| 같은 이벤트가 다시 옴 | 재시작할 때 생길 수 있다. 소비자는 `event_id`로 중복을 거른다 |
| 이벤트 저장이 실패함 | 주문 전체가 취소된다. 테이블이 있는지 먼저 확인한다 |
| Outbox의 오래된 행을 지움 | 새 메시지는 만들어지지 않는다. 탈퇴 회원의 주문 기록으로도 쓰므로 지우기 전에 보관 정책을 확인한다 |

되돌릴 때는 백엔드를 이전 버전으로 배포한다. 커넥터만 멈추거나 삭제해도 주문에는 영향이 없다. 테이블과 토픽은 바로 삭제하지 않는다.

## 로컬 시험 결과 (2026-12-31)

운영과 분리된 PC에서 MariaDB 10.11.11, Kafka 3.9.1, Debezium 3.7.1로 이 폴더의 설정과 실제 주문 코드를 실행했다. 재고 배정은 고정된 센터를 돌려주게 했고 출고 작업 스위치는 껐다.

| 확인 | 결과 |
| --- | --- |
| 커넥터 연결 전에 저장된 주문 1건 | 연결하자마자 발행 |
| 장바구니 주문과 바로구매 100건 | 모두 발행. 키는 `order_id`, 본문은 `payload`와 일치 |
| 이벤트 저장 뒤 롤백한 주문 | 이벤트 없음 |
| Connect 강제 종료 중 주문 20건 | 주문은 모두 저장, 재시작 후 20건 모두 발행. 전체 121건 누락·중복 없음 |
| Outbox 행 삭제 | 새 메시지 없음 |
| 회원 삭제 | 주문은 지워지고 이벤트는 유지 |

운영 환경과 많은 주문이 몰리는 상황은 확인하지 않았다.
