# 전체 상품 `add_product` 백필

MariaDB의 전체 `products`와 `product_disclosures`를 기존 상품 등록 이벤트의 `value` 형식으로 변환하여 Kafka `add_product` 토픽에 발행합니다. **현재 Kafka → MongoDB 컨슈머가 실제 오프셋을 부여**해 기존 `umni.umni` 컬렉션에 저장합니다. 이 스크립트는 MongoDB에 직접 문서를 쓰거나 가짜 오프셋을 만들지 않습니다.

## 범위

- MariaDB `products.image_url`을 그대로 발행합니다. 따라서 우리 이미지 서버의 `/product-images/` URL도 동일하게 복제됩니다.
- 고시 항목 13개를 `disclosure` 객체로 발행합니다. 고시가 없으면 `null`입니다.
- 현재 `add_product` 이벤트와 마찬가지로 **재고·리뷰·Q&A는 포함하지 않습니다.** 기존 상세 API 전체의 처리시간과 직접 비교하려면 별도 설계가 필요합니다.
- 이미 같은 내용의 이벤트가 MongoDB에 있으면 건너뜁니다. 값이 다르면 새 Kafka 메시지로 발행하고 최신 오프셋 문서의 값을 검증합니다. 이력 문서는 유지합니다.

## 실행

백엔드의 Git 비추적 `.env`에 기존 `DB_*`, `MONGO_*`, `KAFKA_BOOTSTRAP_SERVERS`를 설정합니다. `MONGO_COLLECTION`은 기존 컨슈머가 쓰는 `umni`로 지정합니다. 계정과 비밀번호는 저장소에 올리지 않습니다.

```bash
cd backend
pip install -r requirements.txt -r requirements-consumer.txt
python -m scripts.backfill_product_events                # 건수 확인만
python -m scripts.backfill_product_events --publish      # Kafka 발행·MongoDB 검증
```

작업 전 컨슈머가 실행 중인지 확인합니다. 발행 중 오류가 나면 중단하고, 원인을 고친 뒤 다시 실행합니다. 재실행 시 MongoDB에 이미 저장된 동일한 상품 값은 건너뜁니다. 같은 상품의 이력 메시지는 여러 건일 수 있으므로 **문서 건수가 상품 건수와 같을 필요는 없고**, 상품 ID별 최신 `value`가 MariaDB와 일치하는지를 확인합니다.

## 성능 비교 주의

이 컬렉션은 상품 등록 이벤트 기록입니다. 재고 합산이 들어 있지 않고 상품별 최신 이벤트 선택이 필요하므로, 기존 MariaDB 상품 상세 API와 이 컬렉션 조회를 곧바로 비교해 “MongoDB가 더 빠르다”고 결론 내릴 수 없습니다. 이번 백필은 전체 상품 데이터 확보 단계입니다.
