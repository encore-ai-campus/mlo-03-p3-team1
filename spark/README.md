# LOT 통합 재고

`lot_inventory.py`는 `cdc_logistics_inventory_lot`, `cdc_logistics_warehouse_lot_stock`, `cdc_logistics_stock_lot_movement`의 세 토픽을 Spark Structured Streaming으로 읽습니다. Kafka 키·값·오프셋은 MinIO Bronze Parquet에 저장합니다. LOT 이력의 거점·사유·이동 ID는 MariaDB의 `stock_movements`를 `movement_id`로 조회해 Silver에 기록합니다.

변경된 상품은 MariaDB의 커밋된 LOT 잔량을 같은 읽기 트랜잭션에서 다시 집계해 MongoDB `inventory_by_product`의 상품 문서 한 건으로 교체합니다. 이동 이벤트가 여러 파티션에 나뉘거나 순서가 바뀌어도 출발·도착 거점의 수량을 같은 시점에서 읽습니다. 동일 배치를 다시 처리하면 동일 키의 문서와 Parquet 오브젝트를 갱신합니다. 기존 CDC 복제 컬렉션과 Spark 조회 컬렉션은 이름으로 구분합니다.

관리자 상세는 지정 거점의 LOT 보유 수량, 품절·부족 목록, 상품의 전체 거점 수량과 가까운 보유 매장을 표시합니다. 수량이 0개면 품절, 1~10개면 부족입니다. 관측된 LOT 보유 행을 대상으로 집계합니다. 예약·POS와 실제 운송 중 재고를 운영에 연결할 때는 별도 업무 원장을 연계합니다.

## 배포 순서

1. Spark 게이트웨이에 이 디렉터리를 릴리스 경로로 복사합니다. Python 가상환경에서 `requirements.txt`를 설치하고 `.env.example`을 참고해 권한 600의 비공개 환경 파일을 준비합니다. `LOT_KAFKA_PACKAGE`에는 클러스터 Spark·Scala 버전과 일치하는 Kafka 패키지를 지정합니다. `LOT_CHECKPOINT`는 릴리스 간 유지되는 영속 경로입니다.
2. `LOT_ENV_FILE`을 설정한 뒤 `bash run_lot_inventory.sh audit`로 MariaDB 일반 재고와 LOT 합계를 대조합니다. 데이터 보정이 필요하면 승인된 범위에서 `audit --apply --journal <보정-기록>`을 실행하고 다시 `audit`를 실행합니다. 보정은 원본 수량을 유지하며 변경 전 LOT 값을 기록합니다. 확인된 제조 LOT 수량에 영향을 주는 보정은 실사 근거가 필요합니다.
3. `bash run_lot_inventory.sh bootstrap`으로 MongoDB 초기 조회 모델을 만듭니다. 이후 동일 체크포인트로 `bash activate_lot_inventory.sh`를 실행합니다. Spark 드라이버 사용자 서비스가 로그아웃 후에도 실행되도록 게이트웨이의 지속 실행 설정을 확인합니다. 체크포인트와 대응하는 Bronze·Silver 배치 기록을 함께 보존합니다.
4. `bash run_lot_inventory.sh snapshot warehouse_lot_stock stock_lot_movements`로 신호 내용을 확인하고 운영 승인 후 `--apply`를 붙여 기존 Kafka 신호 토픽에 전송합니다. LOT 기준정보가 추가로 필요하면 `inventory_lots`를 같은 방식으로 요청합니다. Kafka의 기존 토픽과 커넥터 오프셋을 유지합니다. 초기 조회 모델은 MariaDB의 일관 스냅샷으로 채우고, Kafka 증분 스냅샷은 원본 보관과 기존 MongoDB CDC 복제본 초기화에 사용합니다.
5. 최초 `bash run_lot_inventory.sh daily` 실행 후 일별 타이머를 확인합니다. 한국시간 00:10에 당일 기준 재고·상태 스냅샷과 전일 LOT 이동 집계를 MinIO Gold에 저장합니다.

MinIO 경로는 `bronze/logistics/lot_inventory/spark/`, `silver/logistics/lot_movements/`, `gold/logistics/inventory_snapshot_daily/`, `gold/logistics/inventory_movement_daily/`입니다. 운영 API는 8005 재고 서비스의 기존 관리자 권한을 사용합니다. Kafka 보존 범위가 체크포인트보다 앞서면 누락된 기간을 복구하고 초기 조회 모델을 다시 대조한 뒤 스트림을 재개합니다.

검증할 때는 테스트 상품의 수량을 11 → 10 → 0으로 바꾸고 MongoDB와 관리자 화면에 품절 상태가 반영되는지 확인합니다. 같은 이동 배치를 재처리한 뒤 거점·LOT 합계, 상품 총량, 이동 ID와 Parquet 오프셋을 대조합니다. 기존 MariaDB 직접 조회와 MongoDB의 응답 시간은 같은 상품·거점과 페이지 크기로 비교합니다.
