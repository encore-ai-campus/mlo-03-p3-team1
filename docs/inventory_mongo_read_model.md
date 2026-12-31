# 관리자 상품별 MongoDB 재고 조회

관리자 상품별 전국 재고 API(`GET /api/v1/admin/inventory/integrated-stock/products/{product_id}`)는 조회 모델을 활성화하면 MongoDB 상품 문서를 우선 읽습니다. 전국 합계와 거점별 재고를 문서에 저장하고, 요청별 부족 기준과 가까운 매장은 API에서 계산합니다. 거점별 상품 목록과 필터는 MariaDB를 사용합니다. [읽기 성능 비교](inventory_mongo_benchmark.md)

## 구성

1. [백엔드 환경변수 예시](../backend/.env.example)의 `MONGO_DB`와 `INVENTORY_READ_MODEL_MONGO_URI`를 설정합니다. API 계정은 `inventory_product_read_model` 및 `inventory_read_model_state` 읽기 권한이 필요합니다. Worker 계정에는 같은 두 컬렉션에 읽기·쓰기 권한을 부여합니다.
2. Worker 환경 파일에 기존 MariaDB `DB_*`와 `KAFKA_BOOTSTRAP_SERVERS`를 지정합니다. MariaDB 계정은 상품·거점·LOT 재고 읽기 권한이 필요합니다. MariaDB·Kafka·MongoDB에 접속할 수 있는 서버에서 **Worker 인스턴스 하나**를 실행합니다.

   ```bash
   cd backend
   python -m services.inventory.inventory_projection_worker
   ```

3. MongoDB의 `inventory_read_model_state`에서 `_id=product_stock`이 `baseline_complete=true`, `ready=true`, `lag_records=0`인지 확인합니다. Inventory API 서버에 `INVENTORY_READ_MODEL_ENABLED=true`를 설정한 뒤 대표 상품의 응답을 MariaDB LOT 잔량과 대조합니다.

상시 실행할 경우 기존 서버의 서비스 관리 도구에서 위 모듈을 등록합니다. systemd를 사용하는 경우 설치 경로와 실행 사용자에 맞춰 아래 설정을 적용합니다.

```ini
[Unit]
Description=OMNI inventory product read model
After=network-online.target

[Service]
User=test
WorkingDirectory=/opt/omni/inventory_projection/backend
EnvironmentFile=/etc/omni/inventory_projection.env
ExecStart=/opt/omni/inventory_projection/backend/.venv/bin/python -m services.inventory.inventory_projection_worker
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

## 갱신과 복구

- Worker는 기존 `cdc_logistics_warehouse_lot_stock` 토픽을 읽습니다. 여러 파티션의 출발·도착 이벤트는 상품 ID로 묶습니다. 상품별 LOT 잔량 전체를 커밋된 MariaDB에서 다시 읽고 문서 한 건을 교체하므로 재처리해도 증감량이 중복 적용되지 않습니다.
- 첫 실행은 Kafka 파티션 끝 위치를 기록한 후 MariaDB 초기 데이터를 읽습니다. 이어서 초기화 중 들어온 변경분을 적용합니다. 문서 저장 뒤에 Kafka 오프셋을 MongoDB 상태 문서에 기록하고 재시작 시 이어서 읽습니다. 오프셋이 유실되거나 Kafka 파티션 구성이 바뀌면 초기 데이터를 다시 채웁니다.
- Kafka 적체, 준비 중인 초기 데이터, 문서 누락, MongoDB 오류, 또는 상태 갱신이 15초 이상 끊긴 경우 상품별 API는 MariaDB로 조회합니다. 워커를 종료하거나 `INVENTORY_READ_MODEL_ENABLED=false`로 설정하면 MariaDB 경로를 사용할 수 있습니다.
- 상품명이나 거점 이름·위치만 바뀐 경우 해당 LOT 수량 이벤트가 발생할 때 문서에 반영됩니다. 이런 메타데이터 변경분을 일괄 반영하거나 Kafka 토픽을 재생성한 뒤에는 Worker를 재시작할 때 `--rebuild`를 붙입니다.
- `lag_records`는 Worker가 구독한 Kafka 토픽 기준입니다. 운영 검증에서는 Debezium과 Kafka 상태, MariaDB 이동 커밋부터 MongoDB 조회 반영까지의 지연도 함께 확인합니다.

## 구현 검증

로컬 MariaDB·MongoDB와 테스트 Kafka로 관리자 인증, MongoDB 응답, 이동 이벤트 한 건으로 출발·도착 동시 갱신, Worker 중단 시 MariaDB 조회, 재시작 시 저장된 오프셋 재사용을 확인했습니다.

상태 확인을 포함한 실제 MongoDB 읽기 함수의 추가 측정에서는 가상 상품 900개, 동시 요청 8개, 방식별 600회 요청을 3번 반복했습니다. p95의 중앙값은 MariaDB LOT 합산 **71.91ms**, MariaDB 기존 집계 조회 **65.79ms**, MongoDB **15.72ms**였습니다. 이 수치는 로컬 읽기 함수의 결과이며 HTTP 인증과 운영 CDC 지연을 포함하지 않습니다.


## ??? ??? LOT ??

- ??? ?? ?? ????? LOT ?? ?? ??? ?? API?? `umnidb.inventory_warehouse_read_model`? ?????. ?????????? ?? ??? ?? ?? ??, ??? ??? ?? API? ?????.
- ?? Projection Worker? MariaDB ?? ??? LOT CDC ??? ? ?? ???? ?????. ?? Worker? ???? ? ???? ??? ?? ??? ?? ?????. ?? ?? ???? `warehouse_projection=true`, `ready=true`, `lag_records=0`? ?????.
- Worker ???? `umnidb.inventory_warehouse_read_model` ?? ? ??? ?? ??, API ???? ?? ??? ?? ??? ?????. ?? ?? ???? ?? ??? ????? MariaDB? ?????.
