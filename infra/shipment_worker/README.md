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

1. 배포 승인 전에 Jenkins의 Publish Over SSH에 `mlo-01-connector`를 등록합니다. 이 연결은 Connector-01의 승인된 설치 명령을 실행할 수 있어야 합니다. Connector-01의 `/etc/omni/`에 root 소유, 모드 600으로 `shipment_lots_migration.env`(MariaDB DDL 계정), `shipment_lots.env`(MariaDB DML과 Kafka), `inventory_projection.env`(MariaDB 조회, Kafka와 MongoDB)를 준비합니다. 계정·비밀번호는 Jenkins 로그와 저장소에 넣지 않습니다.
2. 승인된 점검 구간에 예전 재고 쓰기 배치를 정지하고 운영 DB를 백업합니다. LOT 잔량과 기존 거점별 재고 합계를 비교합니다. 재고 API에는 관리자 조회 모델용 MongoDB 계정과 조회 설정을 준비합니다. 검색 8001도 `🔎 Search` 라벨로 양쪽에 같은 머지 커밋을 올려야 합니다. 기존 출고 자동 워커와 이미 설치한 재고 Projection Worker의 위치도 확인합니다. Projection Worker는 한 인스턴스만 실행해야 합니다.
3. 전환은 PR을 머지해도 자동으로 실행되지 않습니다. 1·2번 준비가 끝나고 127·128의 8000~8005가 모두 현재 `main` 커밋이면, 승인을 받아 Jenkins `mlo-01/inventory`의 `Build with Parameters`에서 `ACTIVATE_SHIPMENT_LOTS`만 켜고 실행합니다. `COMMIT`은 비워 둡니다. 이 실행은 서비스를 배포하지 않습니다. `출고 LOT 전환 및 Connector 워커 설치` 단계가 8000~8005 커밋을 확인합니다. 커밋이 맞으면 Connector-01에서 [설치 스크립트](setup_shipment_lots.sh)를 실행합니다. 설치 스크립트는 [스키마 변경](../../backend/sql/modules/shipment_lot_reservations.sql)을 적용·검증하고 출고 LOT 워커와 관리자 조회 Projection Worker를 systemd에 등록합니다. MariaDB DDL은 자동 커밋되며, 재시도 시 완료된 단계는 다시 실행하지 않습니다.
4. 설치 스크립트가 워커 기동과 MongoDB 초기 적재 완료를 확인한 뒤 DB의 LOT 모드를 켭니다. 모든 앱이 같은 DB 스위치를 사용합니다. 구버전 앱, 권한 오류, 조회 모델 준비 실패가 있으면 활성화 전에 Jenkins 작업을 실패시킵니다.
5. 승인된 테스트 주문으로 예약 시 물리 잔량이 유지되는지, PACKED에서 SHIPPED로 바뀐 뒤 롯별 차감이 한 번만 기록되는지 확인합니다. 두 LOT CDC 토픽의 변경을 기존 S3 Sink가 저장한 Bronze Parquet 오프셋과 대조합니다. MongoDB Projection Worker의 초기 적재와 지연을 점검하고 관리자 화면의 수량도 대조합니다.
6. 장애 시 먼저 쓰기를 중지하고 미확정 예약과 Kafka 오프셋을 보존합니다. DB 실패 시 워커가 해당 이벤트 위치를 커밋하지 않으므로 원인 수정 뒤 같은 소비자 그룹으로 재시작합니다. 보존 기간을 초과하면 미확정 출고를 DB와 대조해 복구합니다. LOT 쓰기가 시작된 뒤 기존 집계로 즉시 되돌리면 수량이 달라지므로, 승인된 복구 절차에서 정합성을 맞춘 뒤 재개합니다.

사용자 화면과 관리자 API 계약은 유지됩니다. MongoDB 관리자 조회 모델의 서버 준비는 [조회 모델 운영 문서](../../docs/inventory_mongo_read_model.md)를 따릅니다. 사용자 상품별 컬렉션에는 기존 조회 모델 설정을 유지합니다.

### 켜기 직전 점검

아래를 모두 확인한 뒤 `ACTIVATE_SHIPMENT_LOTS`를 실행합니다.

| 항목 | 확인 방법 |
| --- | --- |
| 앱 버전 | 127·128의 8000~8005 `/health` `revision`이 모두 현재 `main` 커밋과 같아야 합니다. 한 번에 맞추려면 백엔드와 서비스 라벨 전부에 `🔵 Blue`·`🟢 Green`을 붙인 PR을 머지합니다. 배포한 뒤 켤 때까지 다른 PR은 머지하지 않습니다. |
| Connector-01 패키지 | `python3-venv`가 있어야 설치 스크립트가 가상환경을 만듭니다. (Ubuntu 24.04는 `python3.12-venv`) |
| Connector-01 커넥터 | `product-connector`(8083)와 `lot_bronze_s3_sink_connector01`(8084)의 커넥터·태스크가 `RUNNING`이어야 합니다. 서버의 자동 업데이트가 Kafka Connect를 재시작할 수 있으므로 켜기 직전에 다시 확인합니다. |
| 재고 Projection Worker | DB 이름 잠금 때문에 한 인스턴스만 실행됩니다. 다른 서버에서 실행 중이면 새 워커가 시작하지 못해 전환이 실패하므로 켜기 직전에 멈춥니다. 새 워커가 초기 데이터를 10분 안에 만들지 못하면 스위치를 켜지 않고 실패하며, 이때 멈춘 워커를 다시 시작합니다. |
| 재고와 LOT 합계 | 주문을 멈춘 상태에서 [검증 SQL](../../backend/sql/modules/inventory_lots_verify.sql)의 첫 번째 조회 결과가 0건이어야 합니다. |

`ORDER_LOT_TRACKING_ENABLED`를 켜지 않은 앱이 받은 주문은 기존 재고만 줄이므로 LOT 합계가 어긋날 수 있습니다. `stock_lot_movements`가 없는 `주문 출고` 이동이 원인이면, 승인을 받아 유통기한이 빠른 LOT부터 주문 수량만큼 빼고 같은 `movement_id`로 LOT 이력을 남깁니다. `reconcile_lot_inventory.py --apply`는 최근 LOT부터 빼고 이력을 남기지 않으므로 이 경우에 쓰지 않습니다.
