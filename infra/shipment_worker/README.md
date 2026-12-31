# 출고 자동 작업자

주문의 출고 작업을 피킹 → 포장 → 출고 → 배송 완료로 진행하는 상시 실행 서비스입니다. 코드는 [`backend/services/inventory/shipment_worker.py`](../../backend/services/inventory/shipment_worker.py)에 있고, 재고 서비스(8005)의 배포본으로 별도 systemd 서비스 `omni_shipment_worker`를 실행합니다. 작업 규칙과 스위치는 [백엔드 문서](../../backend/README.md#출고-작업-피킹포장출고)를 참고하세요.

## 동작

- 5초마다 끝낼 작업을 끝내고, 빈 인원만큼 오래된 작업부터 시작합니다.
- 두 서버에 모두 설치합니다. DB의 이름 잠금을 가진 **한 대만 일하고**, 그 서버가 멈추거나 DB 연결이 끊기면 다른 서버가 이어받습니다.
- 작업 하나가 실패해도 다른 작업은 계속하고, 실패한 작업은 다음 번에 다시 시도합니다.
- 스위치가 꺼져 있어도 이미 만든 출고 작업은 끝까지 처리합니다. 출고 작업이 없으면 조회만 합니다.
- 시각은 서버 시계로 계산하므로 두 서버의 시각이 맞아야 합니다.

## 설치

서버 변경이므로 승인을 받고 진행합니다. 자동 작업자 코드가 포함된 재고 서비스를 배포한 뒤 두 서버(127, 128)에서 각각 실행합니다. 새 환경변수와 라이브러리는 없습니다.

```sh
scp infra/shipment_worker/setup_shipment_worker.sh test@<서버 주소>:/tmp/
ssh test@<서버 주소>
sudo bash /tmp/setup_shipment_worker.sh
```

## 운영

```sh
systemctl status omni_shipment_worker
journalctl -u omni_shipment_worker -f
sudo systemctl restart omni_shipment_worker        # 재고 서비스를 배포한 뒤
sudo systemctl disable --now omni_shipment_worker  # 중지. 두 서버에서 모두 실행해야 멈춥니다.
```

- **Jenkins는 이 서비스를 재시작하지 않습니다.** 재고 서비스를 배포하면 두 서버에서 직접 재시작합니다. 재시작하지 않으면 이전 코드로 계속 일합니다.
- 동작 여부는 `backend/`에서 `python -m scripts.manage_shipment_flow status`로 확인합니다. 60초 넘게 확인되지 않으면 `멈춤`으로 표시됩니다.
- `건너뜀` 로그는 고객이 먼저 취소했거나 관리자가 맡은 작업이라는 뜻이며 오류가 아닙니다. `출고 작업 실패`가 반복되면 해당 `shipment_id`를 확인합니다.

## LOT 예약과 출고 완료 차감 전환

결제 트랜잭션에서 직선거리와 가용 LOT 잔량으로 센터를 선택하고 FEFO 순서로 수량을 예약합니다. 실제 잔량은 Connector-01의 별도 서비스가 출고 완료 CDC를 받은 뒤 차감합니다. 관리자의 입출고·이동도 LOT 원장을 사용하며, 예약된 수량은 다른 작업에 사용할 수 없습니다. 기존 주문 출고 기록은 조회 및 반품 대조에 남깁니다.

1. 주문·재고·상품 및 통합 API를 새 코드로 먼저 배포합니다. 모든 인스턴스에서는 초기에는 활성화 플래그를 끈 상태로 운영합니다. 예전 재고 쓰기 코드 및 배치의 실행 여부를 점검합니다.
2. 승인된 점검 구간에 주문·반품·상품 입고·관리자 재고 쓰기를 일시 중단하고 운영 DB를 백업합니다. LOT 잔량과 기존 거점별 재고 합계를 비교합니다. 이동 이력 최대 ID가 1099511627776보다 작은지 확인한 뒤 [스키마 변경](../../backend/sql/modules/shipment_lot_reservations.sql)을 적용합니다. MariaDB DDL은 자동 커밋되므로 각 ALTER 적용 여부를 확인하고 실패 시 전체 스크립트를 곧바로 다시 돌리지 않습니다.
3. Connector-01에 [워커 유닛](omni_shipment_lot_consumer.service)을 별도로 설치합니다. 승인된 DB 계정과 Kafka 접속 설정을 환경 파일에 주입합니다. 기존 출고 상태 워커와 MongoDB Projection Worker는 각자 독립적으로 동작합니다.
4. 주문·재고·상품 및 통합 API 양쪽의 환경에 SHIPMENT_LOT_RESERVATION_ENABLED=true를 함께 반영합니다. 출고 작업 스위치를 켜고 워커가 정상인지 확인한 뒤 쓰기를 재개합니다. 일부 인스턴스만 먼저 플래그를 켜면 같은 상품에 대해 서로 다른 재고 원장을 갱신하게 됩니다.
5. 승인된 테스트 주문으로 예약 시 물리 잔량이 유지되는지, PACKED에서 SHIPPED로 바뀐 뒤 롯별 차감이 한 번만 기록되는지 확인합니다. 두 LOT CDC 토픽의 변경을 기존 S3 Sink가 저장한 Bronze Parquet 오프셋과 대조합니다. MongoDB Projection Worker의 초기 적재와 지연을 점검하고 관리자 화면의 수량도 대조합니다.
6. 장애 시 먼저 쓰기를 중지하고 미확정 예약과 Kafka 오프셋을 보존합니다. DB 실패 시 워커가 해당 이벤트 위치를 커밋하지 않으므로 원인 수정 뒤 같은 소비자 그룹으로 재시작합니다. 보존 기간을 초과하면 미확정 출고를 DB와 대조해 복구합니다. LOT 쓰기가 시작된 뒤 기존 집계로 즉시 되돌리면 수량이 달라지므로, 승인된 복구 절차에서 정합성을 맞춘 뒤 재개합니다.

사용자 화면과 관리자 API 계약은 유지됩니다. MongoDB 관리자 조회 모델의 서버 준비는 [조회 모델 운영 문서](../../docs/inventory_mongo_read_model.md)를 따릅니다. 사용자 상품별 컬렉션에는 기존 조회 모델 설정을 유지합니다.
