# LOT 재고 점검 도구

LOT 기본정보, 거점별 LOT 수량, LOT 이동 이력의 스트림은 [Kafka Connect 운영 문서](../../infra/kafka_connect/admin_lot_cdc/README.md)에 따라 MongoDB와 MinIO Bronze에 적재합니다. 일별 Silver·Gold 집계는 [통합 재고 배치](../../docs/inventory_medallion.md)를 사용합니다.

1. Python 가상환경에 `requirements.txt`를 설치하고 `.env.example`을 참고해 비공개 환경 파일을 준비합니다. `LOT_ENV_FILE`에는 환경 파일 경로를 지정합니다.
2. `bash run_lot_inventory.sh audit`로 MariaDB 일반 재고와 LOT 합계를 대조합니다. 운영 승인을 받은 보정은 `audit --apply --journal <보정-기록>`으로 적용한 뒤 다시 대조합니다.
3. `bash run_lot_inventory.sh snapshot inventory_lots warehouse_lot_stock stock_lot_movements`로 Debezium 증분 스냅샷 신호를 미리 표시합니다. 초기 적재 또는 누락 복구가 필요하면 운영 승인 범위에서 `--apply`를 붙입니다.
