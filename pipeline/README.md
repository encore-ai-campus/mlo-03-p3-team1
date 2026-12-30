데이터 수집부터 가공까지의 과정을 자동화하는 코드를 관리합니다.

## Kafka 상품 검색 색인

`product_search.conf`는 `add_product`의 상품·공시 데이터와 `product_categories.json`의 기존 카테고리 정보를 합칩니다. 브랜드·상품명·분류명·혜택·성분을 `search_all`에 넣고, 상품 ID를 Elasticsearch 문서 ID로 사용합니다. 등록 이벤트를 다시 받아도 기존 문서는 유지됩니다. 수정과 삭제는 별도 이벤트 처리 경로가 필요합니다.

- Kafka 브로커는 `KAFKA_BOOTSTRAP_SERVERS`로 지정합니다. 기본 컨슈머 그룹은 `omni-product-search-es`이며, 필요하면 `KAFKA_PRODUCT_SEARCH_GROUP`으로 바꿀 수 있습니다. 새 그룹은 보관된 메시지를 읽습니다.
- `product_categories.json`을 Logstash 서버에도 복사하고 `PRODUCT_CATEGORY_LOOKUP_PATH`에 절대 경로를 지정합니다. 조회표의 키는 카테고리 ID이고, 각 값은 `ids`(상위 분류를 포함한 ID 배열), `name`, `parent_name`입니다. Kafka 이벤트에는 기존 카테고리 ID와 `disclosure.ingredients`를 담습니다.
- Elasticsearch 설정은 `ELASTICSEARCH_URL`, `ELASTICSEARCH_USERNAME`, `ELASTICSEARCH_PASSWORD`, `ELASTICSEARCH_CA_CERT`, `ELASTICSEARCH_PRODUCT_INDEX`로 지정합니다. 인덱스는 [기존 상품 매핑](../docs/elasticsearch_product.md)으로 미리 생성하고, FastAPI의 검색 대상도 같은 인덱스로 지정합니다.
- 잘못된 이벤트나 조회표에 없는 카테고리의 이벤트는 Logstash 콘솔에 표시됩니다. 원인을 해결한 뒤 해당 상품 이벤트를 다시 처리합니다. 등록 직후 리뷰·찜 수는 0으로 저장합니다.

`product_search.conf`와 `product_categories.json`을 `test` 계정의 설정 폴더에 두고, 설정을 검사합니다. 검사에 통과하면 마지막 `-t`를 빼고 실행합니다.

```sh
export PRODUCT_CATEGORY_LOOKUP_PATH=/home/test/logstash/config/product_categories.json

/usr/share/logstash/bin/logstash \
  --path.settings /etc/logstash \
  --path.data /home/test/logstash/data \
  --path.logs /home/test/logstash/logs \
  -f /home/test/logstash/config/product_search.conf -t
```

## 재고 CDC Bronze

재고 현황과 이동 이력 토픽 및 MinIO 적재 절차는 [재고 CDC Bronze 운영 절차](warehouse_bronze/README.md)를 참고합니다.
