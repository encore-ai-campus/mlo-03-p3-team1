# ES 상품 검색

판매 페이지의 메인 상품 검색인 `GET /api/v1/user/search/storefront/products`는 `PRODUCT_SEARCH_BACKEND=elasticsearch`를 설정하면 Elasticsearch를 사용한다. MariaDB의 상품·분류·공시에서 검색 문서를 만들고, **상품 ID당 문서 한 개**로 ES에 적재한다. [현재 검색 동작](product_search.md)

검색 문서를 생성할 때 `product_disclosures.ingredients`의 전성분을 `search_all`에 포함한다. 공시가 없는 상품도 적재하며, 기존 문서에 성분을 반영하려면 원본에서 검색 문서를 다시 생성해 색인한다.

## 상품명 우선 정렬과 오타 허용 검색

- `rank`와 쇼핑몰의 인기순 `source_reviews`는 검색어의 모든 단어가 **상품명**에 들어간 상품을 먼저 보여준다. 같은 그룹에서 `rank`는 진열 순위·상품 ID, `source_reviews`는 원본 리뷰 수 내림차순·상품 ID를 따른다. 가격·할인율·최신순 등 사용자가 직접 선택한 정렬은 유지한다.
- 정확한 검색 결과가 **0건일 때만** ES 유사 검색을 한 번 더 실행한다. 유사 검색은 결과 수가 크게 늘 수 있으므로 정확한 검색 결과가 있으면 사용하지 않는다.
- 검색어에 3~12자 단어가 하나 이상 있으면 유사 검색을 시도한다. 해당 단어마다 `fuzziness: 1`, `prefix_length: 1`, `max_expansions: 20`으로 후보를 제한한다. 두 글자 이하 또는 12자를 넘는 단어는 정확히 비교한다. 여러 단어는 모두 일치해야 하며, 분류·브랜드 필터도 그대로 적용한다. 예를 들어 `히알`은 정확한 부분 검색으로 `히알루론산`을 찾지만, `히열`은 오타 검색을 하지 않는다.
- `판테녈`은 정확한 결과가 없을 때 `판테놀`과 한 글자 차이인 후보를 찾는다. `브링그링 판테놀`은 두 단어를 각각 비교하므로 `브링그린`과 유사한 브랜드·상품명과 `판테놀`이 함께 일치하는 상품을 찾는다.
- 유사 검색의 `rank`와 `source_reviews`는 ES의 일치 점수를 먼저 사용한다. 상품명의 유사 일치를 점수에 추가하며, 같은 점수면 각각 진열 순위 또는 원본 리뷰 수 순으로 정렬한다. 사용자가 가격·할인율·최신순을 선택했으면 그 정렬을 사용한다.
- 상품명 우선 정렬과 유사 검색은 기존 필드를 사용한다. **ES 인기순은 새 `source_review_count` 필드가 필요하므로 전체 상품 문서를 새 인덱스에 재적재해야 한다.**

## 자동완성과 적용 범위

- 쇼핑몰 **메인 검색창**에서 두 글자 이상 입력하고 250ms 동안 추가 입력이 없으면 기존 `GET /api/v1/user/search/storefront/products`에 `page_size=5`로 요청한다. 이 API가 ES로 설정된 환경에서는 자동완성도 ES 결과를 사용한다.
- 제안은 검색 결과의 첫 5개 상품명과 브랜드를 보여준다. 상품명·브랜드·분류의 부분 일치로 후보를 찾고, ES에서는 색인된 성분도 검색한다. `sort=source_reviews`로 상품명 일치와 원본 리뷰 수를 따른다. 제안을 선택하면 그 상품명으로 검색한다. 제안 조회가 실패해도 직접 검색할 수 있다.
- 오타 허용 검색은 판매 검색 API의 **ES 경로**에만 적용한다. 매장 재고·상품 Q&A가 사용하는 `/search/products`는 MariaDB 검색을 유지한다. 상품명 우선 정렬은 ES와 MariaDB 양쪽에 적용한다.

## ‘인기순’의 실제 기준

쇼핑몰의 ‘인기순’은 MariaDB `products.review_count`에서 온 원본 리뷰 수(`source_review_count`)를 사용한다. 판매량이나 조회수는 사용하지 않는다. `rank`는 별도 진열 순위로, [수집 코드](../backend/scripts/extract_oliveyoung_har.py)가 카테고리 목록의 `data-number`를 읽어 저장한다. 여러 카테고리에 있으면 가장 작은 값을 사용하고, 값이 없으면 `99999`로 처리한다.

검색 시 ES가 색인된 `source_review_count`로 정렬한다. 검색 결과 카드의 현재 재고와 리뷰·찜 표시값은 해당 페이지의 상품 ID로 MariaDB에서 한 번에 조회하며, 이 조회는 검색 순위를 다시 정하지 않는다. 쇼핑몰에서 새로 작성한 리뷰는 `reviews` 테이블에 저장되고 `products.review_count`를 늘리지 않으므로, 현재 인기순에도 반영되지 않는다. 원본 `products.review_count`가 변경되면 상품 CDC 소비자가 **해당 상품 문서 하나**를 갱신해야 새 순위가 적용된다. 운영 CDC 토픽 이름 전환과 소비자 실행 상태는 별도로 확인해야 한다.

## 배포 시 확인할 점

운영 주소의 `/api/v1/user/search/` 요청은 HAProxy가 검색 서비스 **8001**로 보낸다. 검색 코드를 바꾸면 `🔎 Search` + `🔵 Blue` + `🟢 Green` 라벨로 8001을 배포한다. `⚙️ Backend` 라벨은 통합 앱 **8000**만 배포한다. [백엔드 배포 문서](../infra/jenkins/backend/README.md)

운영 판매 사이트의 메인 검색에서 측정한 MariaDB와 ES의 처리량 및 응답 시간은 [운영 상품 검색 부하테스트](rdb_search_load_test.md)에 정리했다.

## 지금 만든 파일

| 파일 | 역할 |
| --- | --- |
| `backend/sql/modules/product_search_documents.sql` | 상품당 한 행을 보관할 MariaDB 검색용 테이블의 생성 SQL |
| `backend/services/search/repositories/product_search_document_repository.py` | 원본 상품·분류 정보를 결합해 검색 문서를 만들고, 물리 테이블에 저장하거나 다시 읽음 |
| `backend/scripts/build_product_search_documents.py` | 원본 상품에서 검색 문서를 만들어 `product_search_documents`를 채움 |
| `backend/scripts/index_product_search_documents.py` | 검색용 테이블만 읽어 새 ES 테스트 인덱스를 만들고 문서를 일괄 적재 |
| `backend/scripts/product_search_es.py` | ES 필드와 분석기 설정인 **매핑**(`index_mapping()`), ES 연결(`es_request()`), 테스트 검색 쿼리(`search_query()`)를 정의 |
| `backend/scripts/check_elasticsearch_product_search.py` | 상품 한 건으로 색인과 검색이 되는지 빠르게 확인. `--from-table`로 물리 테이블 경로도 확인 가능 |
| `backend/services/search/tests/test_product_search_documents.py` | 문서 저장 형식, 물리 테이블만 읽는 적재 경로, ES 일괄 적재 실패 처리를 검증 |

## 팀원이 실행하는 순서

1. MariaDB와 ES에 접속할 수 있는 환경에서 `backend/.env`를 설정한다. DB에는 기존 `DB_*` 설정을 사용한다. ES에는 `ELASTICSEARCH_URL`, `ELASTICSEARCH_USERNAME`, `ELASTICSEARCH_PASSWORD`, `ELASTICSEARCH_CA_CERT`를 설정한다. 인증서는 팀에서 전달받아 `backend/http_ca.crt`에 두고, `backend/`에서 명령을 실행할 때 `ELASTICSEARCH_CA_CERT=http_ca.crt`로 지정할 수 있다.
2. 승인된 테스트 MariaDB에 테이블 생성 SQL을 적용한 뒤, `backend/`에서 상품 ID 2를 먼저 저장하고 색인한다.

```sh
python -m scripts.build_product_search_documents --product-id 2 --apply
python -m scripts.index_product_search_documents --product-id 2 --apply
```

3. 두 번째 명령이 출력한 인덱스명을 사용해 Kibana Dev Tools에서 `GET /<인덱스명>/_mapping`, `GET /<인덱스명>/_count`, `GET /<인덱스명>/_doc/2`를 확인한다. 한 건이 확인되면 두 명령에서 `--product-id 2`를 `--all`로 바꿔 전체 적재를 검증한다. [백엔드 실행 안내](../backend/README.md)

## 진행 상태

| 작업 | 상태 |
| --- | --- |
| 테스트 ES 구성, 매핑, `_analyze` | 연결과 인덱스 생성을 확인했다. 실제 테스트 인덱스에서 매핑과 `브링그린`의 `브링` 토큰을 확인했다. |
| MariaDB 검색용 물리 테이블 생성·갱신 | `product_search_documents` 생성 SQL과 갱신 스크립트를 작성했다. MariaDB 원본에서 문서 2,416건을 생성해 확인했다. 연결된 MariaDB에는 물리 테이블이 아직 없다. |
| 물리 테이블에서 Bulk 적재 | MariaDB 원본으로 채운 로컬 임시 SQLite 테이블을 사용해 테스트 ES에 2,416건을 적재했다. 대표 검색어의 결과 건수와 순서를 MariaDB와 대조했다. 실제 MariaDB 물리 테이블에서의 전체 적재는 검증이 남아 있다. |
| MariaDB 원본에서 전체 재적재 | 등록·수정 동기화와 같은 문서 구조로 별도의 ES 인덱스를 생성한다. 기존 판매 사이트의 메인 검색도 ES를 사용하며 조회 인덱스는 배포 설정에서 지정한다. |

## 1. 상품 문서

```text
MariaDB 원본 상품·분류·공시
    → 상품 ID 기준으로 결합
    → ES 인덱스에 상품 ID당 문서 한 개로 색인
    → FastAPI가 ES에서 상품 검색·정렬·페이지 조회
```

[카탈로그 저장소](../backend/services/product/repositories/catalog_repository.py)의 `read_catalog()`가 사용하는 상품·분류·진열 정보의 결합 방식을 참고한다. 여러 진열 분류는 배열로 만든다. 신규 인덱스를 조회할 때 판매 화면에 필요한 평점·리뷰 수·찜 수는 재고와 함께 검색 결과 페이지의 상품 ID를 기준으로 MariaDB에서 읽는다.

전체 적재는 MariaDB 원본을 읽어 바로 새 ES 인덱스를 만들 수 있다. 기존 `product_search_documents` 경유 적재 스크립트도 사용할 수 있다. 고객의 검색 요청에서는 **ES 인덱스**에서 검색 결과를 조회한다. 재고·평점·리뷰 수·찜 수는 신규 검색 문서에서 제외한다.

### 필드 출처

원본 컬럼 값은 MariaDB에서 확인한 이름을 그대로 사용한다. API 이름인 `name`, `brand`, `price` 등은 응답을 만들 때 변환한다. [카탈로그 테이블 정의](../backend/sql/modules/product_catalog.sql)

| ES 필드 | MariaDB 출처 및 용도 |
| --- | --- |
| `product_id`, `category_id` | `products`의 상품 ID와 대표 분류 ID. `product_id`는 문서 `_id`와 마지막 정렬 키로도 사용 |
| `brand_name`, `product_name`, `flags` | `products`의 브랜드명·상품명·혜택. 브랜드 필터는 `brand_name` 사용 |
| `list_price`, `sale_price` | `products`의 정가·판매가. 가격순 정렬은 `sale_price` 사용 |
| `image_url` | `products`의 이미지 주소. 검색 결과 카드에 사용 |
| `product_category_links` | 같은 이름의 테이블에서 `category_id`, `display_rank`를 상품별 배열로 담음 |

아래 필드는 검색용 문서를 만들 때 계산한다.

| 파생 필드 | 만드는 방법과 용도 |
| --- | --- |
| `search_name` | `brand_name`과 `product_name`을 이어 붙이고 소문자로 바꿔 공백을 제거한 값 |
| `search_all` | `search_name`, 분류 경로, `products.flags`, `product_disclosures.ingredients`를 각각 정규화한 배열 |
| `category_ids` | 대표·추가 분류 ID와 해당 상위 분류 ID를 중복 없이 포함한 필터용 배열 |
| `display_rank` | `product_category_links.display_rank`의 상품별 최솟값. 순위가 비어 있으면 `99999` |
| `discount_pct` | `list_price`와 `sale_price`에 현재 검색 SQL의 할인율 계산식을 적용 |

## 2. 매핑과 검색 예시

아래는 테스트용 Kibana Dev Tools 예시다. 정규화한 값을 `keyword` 필드에 저장하고, 같은 값의 2~12자 부분 문자열을 `.grams` 하위 필드에 색인한다. `brand_name`은 소문자로 정규화한 키워드로 필터링하며 원본 값은 `_source`에서 읽는다. 검색 응답에 전달하는 `product_category_links` 배열도 `_source`에서 읽는다. [다중 필드](https://www.elastic.co/docs/reference/elasticsearch/mapping-reference/multi-fields) · [n-gram 필터](https://www.elastic.co/docs/reference/text-analysis/analysis-ngram-tokenfilter) · [키워드 정규화](https://www.elastic.co/docs/reference/elasticsearch/mapping-reference/normalizer)

```http
PUT /products_v1
{
  "settings": {
    "index.max_ngram_diff": 10,
    "analysis": {
      "filter": {
        "product_grams": { "type": "ngram", "min_gram": 2, "max_gram": 12 }
      },
      "analyzer": {
        "product_substring": { "tokenizer": "keyword", "filter": ["product_grams"] }
      }
    }
  },
  "mappings": {
    "properties": {
      "product_id": { "type": "unsigned_long" },
      "category_id": { "type": "long" },
      "brand_name": { "type": "keyword", "normalizer": "lowercase" },
      "product_name": { "type": "keyword", "index": false, "doc_values": false },
      "flags": { "type": "keyword", "index": false, "doc_values": false },
      "list_price": { "type": "long" },
      "sale_price": { "type": "long" },
      "image_url": { "type": "keyword", "index": false, "doc_values": false },
      "product_category_links": { "type": "object", "enabled": false },
      "search_name": {
        "type": "keyword",
        "fields": { "grams": { "type": "text", "analyzer": "product_substring" } }
      },
      "search_all": {
        "type": "keyword",
        "fields": { "grams": { "type": "text", "analyzer": "product_substring" } }
      },
      "category_ids": { "type": "long" },
      "display_rank": { "type": "long" },
      "discount_pct": { "type": "integer" }
    }
  }
}
```

샘플 문서에서 분류와 혜택은 서로 다른 배열 요소에 있다. 아래 검색 쿼리는 두 요소에 걸쳐 일치하는 상품을 찾는다. 실제 적재는 상품 ID를 `_id`로 지정해 `_bulk`로 보내고, 배치 응답의 `errors`와 각 작업 결과를 확인한다. [Bulk API](https://www.elastic.co/docs/api/elasticsearch/operation/operation-bulk)

```http
PUT /products_v1/_doc/101?refresh=wait_for
{
  "product_id": 101,
  "category_id": 901,
  "brand_name": "라운드랩",
  "product_name": "독도 수분 크림",
  "flags": "쿠폰,증정",
  "list_price": 20000,
  "sale_price": 15000,
  "image_url": null,
  "product_category_links": [{ "category_id": 901, "display_rank": 12 }],
  "search_name": "라운드랩독도수분크림",
  "search_all": ["라운드랩독도수분크림", "더모코스메틱스킨케어", "쿠폰,증정"],
  "category_ids": [900, 901],
  "display_rank": 12,
  "discount_pct": 25
}
```

```http
GET /products_v1/_analyze
{
  "analyzer": "product_substring",
  "text": "더모코스메틱스킨케어"
}
```

```http
GET /products_v1/_search
{
  "from": 0,
  "size": 40,
  "track_total_hits": true,
  "_source": [
    "product_id", "category_id", "brand_name", "product_name", "flags",
    "list_price", "sale_price", "image_url", "product_category_links"
  ],
  "query": {
    "bool": {
      "filter": [
        { "term": { "search_all.grams": "더모코스메틱" } },
        { "term": { "search_all.grams": "쿠폰" } }
      ]
    }
  },
  "sort": [
    { "display_rank": "asc" },
    { "product_id": "asc" }
  ]
}
```

### 기존 검색과 맞출 조건

- 기존과 같이 공백 기준으로 최대 10단어를 사용한다. 단어마다 `bool.filter` 조건을 하나씩 넣어 모든 단어가 포함되도록 한다. 공백 검색은 FastAPI에서 즉시 빈 페이지를 반환한다. [기존 검색어 처리](../backend/common/search.py) · [Boolean 쿼리](https://www.elastic.co/docs/reference/query-languages/query-dsl/query-dsl-bool-query)
- `include_categories=false`에서는 `search_name.grams`를 조회한다. `brand`와 `category_id`가 들어오면 각각 `brand_name`, `category_ids`에 정확 일치 필터를 추가한다.
- 1글자 또는 12글자를 넘는 단어는 정규화한 원문 필드의 `wildcard`로 처리하는 안을 검증한다. 검색어에 들어 있는 ES 패턴 특수문자는 리터럴로 처리하고, 이 경로의 지연 시간은 별도로 기록한다. [Wildcard 쿼리](https://www.elastic.co/docs/reference/query-languages/query-dsl/query-dsl-wildcard-query)
- FastAPI는 ES의 `_source`를 기존 `data.items` 형식으로 변환한다. 예를 들어 `product_name`은 `name`, `sale_price`는 `price`, `product_category_links`는 `links`에 대응한다. `data.total`은 `hits.total.value`에서 가져온다. 첫 적용에서는 `from/size`로 페이지를 유지한다. 기본 10,000건 범위를 넘는 페이지가 필요해지면 `search_after`와 커서 방식 전환을 검토한다. [검색 페이지네이션](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/paginate-search-results)

## 3. 재고 조회와 인덱스 갱신

- **판매 사이트 상품 검색**에서 ES는 상품 ID·상품 정보·건수를 반환한다. 기존 화면이 사용하는 `items[].stock`은 현재 페이지의 상품 ID를 모아 MariaDB의 기존 온라인 재고 조회로 한 번에 읽어 응답에 합친다. 이 조회는 매칭과 정렬이 끝난 뒤 품절 표시와 구매 버튼 상태를 위해 사용한다. [온라인 재고 조회 코드](../backend/common/stock/queries.py)
- **매장 재고 찾기**에서 키워드로 상품을 찾는 부분은 MariaDB 상품 검색을 사용한다. 선택한 매장의 상품별 수량과 상품별 보유 매장 목록은 기존 매장 재고 API에서 조회한다. 이 API는 MariaDB의 `warehouse_stock`에서 오프라인 매장의 재고를 읽는다. [매장 재고 API](../backend/services/inventory/api/store_stock.py)
- 전체 재적재는 원본 상품으로 새 인덱스를 채우고, 상품 수와 대표 검색 결과를 대조한 뒤 조회 대상을 전환한다.
- 상품 본문이 바뀌면 CDC 소비자가 현재 값으로 같은 ID의 검색 문서를 갱신한다. 삭제 이벤트를 처리할 때 MariaDB에 상품이 없으면 ES 문서도 제거한다.

## 4. 기존 검색 인덱스 백필과 상품 CDC

`backend/`에서 `python -m scripts.sync_product_search --rebuild --apply`를 실행하면 MariaDB 원본 전체를 읽어 새 ES 인덱스를 만든다. 새 인덱스의 주소와 문서 수를 출력하며, 적용 전 `--apply`를 생략해 읽기 전용으로 미리 볼 수 있다. 검증 후 검색 API와 CDC 색인 대상이 같은 신규 인덱스를 가리키도록 전환한다.

이번 `source_review_count` 추가에는 기존 운영 인덱스의 모든 상품 문서를 새 인덱스에 재적재해야 한다. 새 인덱스에서 문서 수·필드 값·상품명 우선 및 리뷰 수 정렬을 확인한 뒤, 검색 서비스(8001)와 CDC 소비자의 대상 인덱스를 함께 전환한다. 새 검색 코드를 기존 필드가 없는 인덱스에 먼저 연결하면 인기순 응답이 실패할 수 있다. 전환 전의 인덱스와 서비스 설정을 기록해 롤백에 사용한다. 운영 인덱스 생성·전환과 8001 배포·소비자 재시작은 각각 승인 후 수행한다.

`backend/`에서 `python -m scripts.sync_product_search --all`을 실행하면 MariaDB의 상품 ID와 `ELASTICSEARCH_PRODUCT_INDEX`의 문서 ID를 대조한다. `--product-id <상품ID>`로 한 건을 확인할 수 있다. 쓰기를 승인한 뒤 같은 명령에 `--apply`를 붙이면 원본 상품과 분류·공시 정보를 기존 검색 문서 형식으로 조합해 누락된 ID만 추가한다. Bulk의 `create` 작업을 사용하므로 동시에 같은 ID가 생성되면 기존 문서가 유지된다. 인덱스와 매핑은 기존 검색 설정을 사용한다.

`python -m scripts.sync_product_search --follow --apply`는 Kafka `cdc_shop_product`를 별도 소비자 그룹으로 읽는다. 상품 ID의 최신 MariaDB 데이터로 검색 문서를 만들고, 상품이 삭제됐으면 같은 ID의 문서를 삭제한다. Elasticsearch에 반영된 뒤 Kafka 오프셋을 커밋한다. 이 작업은 전용 워커에서 실행하며 같은 인덱스에 쓰는 기존 Logstash 작업이 있다면 전환 시점을 맞춘다. 초기에는 백필 후 CDC 워커를 시작하고, 지연 없이 상품이 반영되는지 등록·수정 테스트로 확인한다. 토픽 변경은 `/search/products`와 `/search/storefront/products` 경로·요청 형식·ES 인덱스 매핑을 바꾸지 않는다.

상품 본문 변경은 `cdc_shop_product`에서 반영한다. 분류 연결이나 공시만 변경됐을 때 즉시 재색인하려면 별도 변경 수집 경로가 필요하다. 리뷰와 찜 수는 판매 검색 결과를 조립할 때 MariaDB에서 조회한다.

### 2026-12-31 색인 전환

별칭 `shop_products_v1`을 `source_review_count`가 있는 `omni-products-projection-3c099202a54f`로 옮겼다. 상품 11,320개가 MariaDB와 모두 일치했다. 이전 색인 `omni-products-projection-ece3e7c4204e`는 되돌리기용으로 남겨 두었다. 이 색인에는 전환 이후의 상품 변경이 반영되지 않는다.

Logstash는 ES-01(`192.168.0.130`)에서 systemd 서비스 `omni_product_search_logstash`로 실행한다. 서버를 재부팅하거나 프로세스가 멈추면 자동으로 다시 시작한다. 서비스는 `test` 계정으로 `/home/test/logstash/omni-cdc.Wh2djk/run-logstash.sh`를 실행하며, 서비스 파일은 [`infra/logstash/omni_product_search_logstash.service`](../infra/logstash/omni_product_search_logstash.service)이다. 같은 스크립트를 직접 실행하면 중복되므로 `systemctl`로만 시작·중지한다. Debian 패키지가 설치한 `logstash.service`는 쓰지 않는다.

```sh
sudo systemctl status omni_product_search_logstash
sudo systemctl restart omni_product_search_logstash
tail -f /home/test/logstash/logs-cdc/logstash-plain.log
```

필드를 추가할 때는 Logstash를 멈추고, 소비 지연이 0인지 확인한 뒤 별칭과 Logstash 설정을 함께 바꾼다. 예전 설정으로 실행하면 상품이 수정될 때 새 필드가 빠진 문서로 덮어써 검색이 503이 된다.

### Logstash 전환

Logstash를 사용하는 환경에서는 [상품 검색 파이프라인 예제](../infra/logstash/product_search.conf.example)를 사용한다. Kafka 입력은 `cdc_shop_product`이며, MariaDB JDBC 조회로 상품·분류·공시를 합쳐 신규 매핑과 같은 검색 문서를 만든다. Kafka 이벤트에 들어 있는 과거 값은 문서 생성에 사용하지 않는다. MariaDB에 현재 상품이 있으면 `index`, 삭제 이벤트이고 상품이 없으면 `delete`를 실행한다. 변환·조회 실패 이벤트는 `PRODUCT_SEARCH_FAILED_EVENTS_PATH`에 보관한다.

- MariaDB JDBC 드라이버 JAR 경로와 연결 정보는 `MARIADB_JDBC_DRIVER_PATH`, `MARIADB_JDBC_URL`, `MARIADB_JDBC_USER`, `MARIADB_JDBC_PASSWORD`로 설정한다. DB 계정에는 상품 검색 원본 테이블의 조회 권한을 부여한다.
- Kafka 브로커와 별도 소비자 그룹은 `KAFKA_BOOTSTRAP_SERVERS`, `PRODUCT_SEARCH_KAFKA_GROUP_ID`로 설정한다. 운영 파이프라인에서는 이벤트 순서를 유지하도록 `pipeline.workers: 1`, `pipeline.ordered: true`를 설정한다. 오프셋 복구를 위해 Logstash의 영속 큐 사용 여부도 확인한다.
- ES 연결에는 `ELASTICSEARCH_URL`, `ELASTICSEARCH_USERNAME`, `ELASTICSEARCH_PASSWORD`, `ELASTICSEARCH_CA_CERT`를 사용한다. `ELASTICSEARCH_PRODUCT_INDEX`에는 검증한 신규 인덱스 이름을 지정한다.
- 전환 전에 호스트에서 `logstash --config.test_and_exit -f <설정경로>`로 설정을 확인하고, 새 인덱스의 등록·수정 테스트와 소비 지연을 확인한다. Python CDC 워커와 Logstash 중 한 경로를 새 인덱스에 연결한다. 관리자 등록 API, MongoDB 상세 조회, Logstash의 전환을 확인한 뒤 기존 `add_product` 발행과 토픽 정리를 진행한다.

## 5. 작업 순서와 역할

1. **두 사람이 같은 예시 상품을 정한다.** MariaDB에서 상품 ID 하나를 골라 대표 분류·추가 진열 분류·혜택을 조회한다. 같은 상품으로 물리 테이블의 한 행과 ES 문서 한 개를 만든다.
2. **테스트 ES에서 한 건을 검색한다.** `_mapping`으로 필드와 타입을 확인하고, `_analyze`와 `_search`로 실제 상품명·브랜드·두 단어 검색이 원하는 상품을 찾는지 확인한다.
3. **전체 적재와 API 검증으로 확대한다.** 같은 데이터로 물리 테이블을 채워 전체 Bulk 적재를 진행한다. 현재 MariaDB API와 ES의 상품 ID·순서·전체 건수가 맞는 것을 확인한 뒤 Locust로 부하를 측정한다.

| 담당 | 작업 | 완료 기준 |
| --- | --- | --- |
| 1명 · 인덱스와 적재 | 테스트 ES 구성, 매핑과 `_analyze` 검증, MariaDB 검색용 물리 테이블 생성·갱신, 이 테이블에서 Bulk 적재·삭제 | 상품당 한 행과 문서 한 개, 샘플 필드 일치, 재실행 시 중복 없이 갱신, 삭제 반영 |
| 1명 · 검색 API와 성능 검증 | FastAPI 쿼리 변환, 기존 API 응답과 정렬 유지, MariaDB 결과 비교, Locust 실행 | 대표 검색어의 상품 ID·순서·`total` 비교 완료, RPS·p95·p99·실패율 비교표 작성 |

처음에는 둘이 **샘플 상품 문서 한 개와 비교 요청 목록**을 같이 확정한다. 그다음 적재 담당은 전체 데이터를 색인하고, API 담당은 샘플 문서로 쿼리와 응답 변환을 병렬로 개발한다.

## 6. 결과와 부하 테스트

- 같은 데이터에서 `라운드 독도`, `더모코스메틱 쿠폰`, `include_categories=false`, 카테고리 필터, 가격순 2페이지, 결과 없음, 한 글자와 긴 검색어를 비교한다.
- 검색 결과가 다른 경우 **상품 ID 집합**, **정렬 순서**, **전체 건수** 중 무엇이 다른지 기록한다. 영문 대소문자와 DB 정렬 규칙 차이도 확인한다.
- 재고만 변경한 뒤 같은 검색어를 요청해 검색 결과의 상품 ID·순서·건수는 유지되고, 화면에 표시되는 재고 수량은 해당 온라인·매장 재고 API의 최신 값을 따르는지 확인한다.
- Locust는 두 방식 모두 같은 검색어 비율·페이지 크기·가상 사용자 수·측정 시간을 사용한다. API 응답 지표와 함께 MariaDB·ES의 CPU, ES 인덱스 크기, 적재 시간도 기록한다.

운영 MariaDB 기준선을 측정했다. Elasticsearch 연결 후 같은 검색 API 시나리오와 중단 기준으로 처리량과 지연을 비교한다.
