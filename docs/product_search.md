# 쇼핑몰 상품 검색

판매 페이지의 메인 검색은 `PRODUCT_SEARCH_BACKEND=elasticsearch` 설정 시 Elasticsearch에서 상품을 찾고 정렬하며, MariaDB에서 최신 재고와 화면용 집계를 읽습니다. `source_reviews`도 원본 리뷰 수를 색인한 새 ES 인덱스에서 정렬합니다. 메인 검색의 기본 설정과 매장 재고·상품 Q&A의 상품 검색은 MariaDB입니다.

ES 인기순은 검색 요청마다 MariaDB의 리뷰 수를 조회하지 않습니다. 색인 구축 시 `products.review_count`를 각 ES 상품 문서에 저장하고, 원본 상품의 리뷰 수가 바뀌면 상품 CDC 소비자가 해당 문서를 갱신합니다. 쇼핑몰에서 새로 작성한 리뷰는 `reviews` 테이블에 저장되며 현재 인기순 기준인 원본 리뷰 수에는 합산되지 않습니다. 운영 CDC 연결 상태에 따라 색인 갱신이 지연되거나 누락될 수 있으므로 전환 시 소비자와 토픽을 확인해야 합니다.
(#81 서버 검색 전환, #88 단어 분리·혜택 표시 검색 추가, 검색 결과 상품 정보 포함)

## API

- 판매 페이지 메인 검색 `GET /api/v1/user/search/storefront/products`
- 매장 재고·상품 Q&A 검색 `GET /api/v1/user/search/products`

| 파라미터 | 기본값 | 설명 |
| --- | --- | --- |
| `q` | (필수) | 검색어, 최대 150자. 빈 값이나 공백만 보내면 빈 결과 반환 |
| `include_categories` | `true` | `true`면 분류명과 혜택 표시도 검색하며, Elasticsearch는 색인된 성분도 검색. `false`면 브랜드·상품명만 검색 |
| `sort` | `rank` | `rank`(진열 순위), `source_reviews`(메인 검색 전용, 원본 자료의 리뷰수 내림차순), `low`/`high`(판매가), `sale`(할인율), `new`(상품 ID 내림차순), `id`(상품 ID 오름차순) |
| `category_id` | 없음 | 지정한 분류와 바로 아래 분류로 결과 제한. 대표 분류와 추가 진열 분류 모두 확인 |
| `brand` | 없음 | 브랜드명이 정확히 같은 상품으로 결과 제한 |
| `page`, `page_size` | `1`, `40` | 페이지네이션 (`page_size` 최대 100) |

응답의 `data`에 상품 목록(`items`), 필터를 적용한 전체 건수(`total`), 페이지 정보가 들어갑니다. 상품에는 첫 화면 카탈로그와 같은 가격·혜택·온라인 재고(`stock`)·평점 비율(`rating`) 등의 필드가 있고, 진열 분류는 `links`에 담깁니다. 카탈로그와 MariaDB 검색 응답의 `source_review_count`는 원본 자료의 리뷰수이며 `reviews`는 Shop에 등록된 리뷰까지 합한 값입니다.

```json
{
  "success": true,
  "data": {
    "items": [
      {
        "id": 1, "category": 103, "brand": "라운드랩", "name": "독도 수분 크림 80ml",
        "list": 20000, "price": 15000, "source_review_count": 10, "reviews": 12, "likes": 1,
        "image": "https://...", "flags": "쿠폰,증정", "stock": 18, "rating": 96,
        "links": [{"category": 103, "position": 1}, {"category": 1101, "position": 2}]
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 40
  },
  "message": null
}
```

화면은 `rememberProducts()`(`frontend/shop/src/services/catalog.js`)로 응답을 화면용 상품 객체로 바꿔 그대로 표시합니다.
이미 받아둔 상품은 최신 값으로 갱신하고, 첫 화면 이후 추가된 상품은 목록에 더하므로 장바구니·찜·상품 상세에서도 검색 후 최신 정보를 씁니다.

## 검색 규칙

- `rank`와 `source_reviews`는 검색어의 모든 단어가 상품명에 포함된 상품을 먼저 보여준다. `rank`는 같은 그룹 안에서 진열 순위와 상품 ID, 쇼핑몰의 인기순인 `source_reviews`는 원본 리뷰 수 내림차순과 상품 ID를 따른다. 가격·할인율·최신순 등 선택한 정렬은 그대로 적용한다. 이 규칙은 MariaDB와 Elasticsearch 검색에 모두 적용된다.

- 검색어를 공백 기준으로 나누고 소문자로 바꿉니다. 예를 들어 `LANEIGE 수분 크림`은 `laneige`, `수분`, `크림` 세 단어로 검색합니다. 11개 이상 입력하면 처음 10개를 사용합니다.
- 각 단어는 아래 항목 중 한 곳에 **포함**되면 일치합니다(`LIKE '%단어%'`). **모든 단어가** 일치해야 하며(AND), 단어마다 일치하는 항목은 달라도 됩니다.

| 검색 항목 | 컬럼 | `include_categories=false` |
| --- | --- | --- |
| 브랜드 + 상품명 (이어 붙여 비교) | `products.brand_name`, `products.product_name` | 검색 |
| 진열 분류 (대분류 + 소분류, 이어 붙여 비교) | 대표 분류와 `product_category_links`의 추가 분류 | 제외 |
| 혜택 표시 (쿠폰·증정·오늘드림 등) | `products.flags` | 제외 |

- 비교할 필드의 영문은 소문자로 바꾸고 스페이스를 제거합니다. `%`, `_`, `!`는 일반 문자로 검색합니다. `include_categories=false`여도 `category_id`와 `brand` 필터는 적용됩니다.
- `라운드 독도`는 브랜드명 `라운드랩`에 `라운드`, 상품명 `1025 독도 토너`에 `독도`가 포함되어 일치할 수 있습니다.
- `더모코스메틱 쿠폰`은 `더모코스메틱`이 분류명에, `쿠폰`이 혜택 표시에 포함된 상품도 찾습니다.

## 화면별 사용

| 화면 | 파라미터 |
| --- | --- |
| 쇼핑몰 상품 검색 | 기본값 `include_categories=true`, 선택한 정렬·분류·브랜드 |
| 매장 재고 찾기 상품 검색 | 기본값 `include_categories=true`, `sort=id`, 선택한 분류 |
| 상품 Q&A 상품 선택 | `include_categories=false`, `sort=id` |

## MariaDB 검색 조건과 조회 순서

아래는 **한 단어**에 대해 실제 코드가 추가하는 조건이다. `:pattern0`에는 예를 들어 `%더모코스메틱%`가 들어간다.

```sql
(
    LOWER(REPLACE(CONCAT_WS('', p.brand_name, p.product_name), ' ', ''))
        LIKE :pattern0 ESCAPE '!'
    OR (
        :include_categories
        AND LOWER(REPLACE(COALESCE(p.flags, ''), ' ', '')) LIKE :pattern0 ESCAPE '!'
    )
    OR (
        :include_categories
        AND EXISTS (
            SELECT 1
            FROM product_categories c
            LEFT JOIN product_categories parent ON parent.category_id = c.parent_id
            WHERE (
                c.category_id = p.category_id
                OR EXISTS (
                    SELECT 1
                    FROM product_category_links l
                    WHERE l.product_id = p.product_id
                      AND l.category_id = c.category_id
                )
            )
            AND LOWER(REPLACE(CONCAT_WS('', parent.category_name, c.category_name), ' ', ''))
                LIKE :pattern0 ESCAPE '!'
        )
    )
)
```

검색 조건은 단어마다 반복해서 만들고, 여러 단어의 조건을 `AND`로 연결합니다.

| 순서 | 조회 | 실제 동작 |
| --- | --- | --- |
| 1 | 검색 결과 전체 건수 | 검색어와 선택 필터를 적용한 `SELECT COUNT(*)` |
| 2 | 현재 페이지의 상품 ID | 같은 조건을 적용한 `SELECT p.product_id`에 정렬과 `LIMIT / OFFSET` 적용 |
| 3 | 현재 페이지의 상품 정보 | `WHERE product_id IN (...)`으로 가격·이미지·혜택을 불러오고, 온라인 재고 및 리뷰·찜 집계를 합침 |
| 4 | 현재 페이지의 진열 분류 | `product_category_links`에서 상품별 분류 ID와 진열 순서를 조회해 `links`에 추가 |

페이지에 상품이 있으면 **SQL 4개**, 검색 결과가 없거나 범위를 벗어난 페이지면 **SQL 2개**를 실행합니다. 상세 정보를 합친 뒤 응답의 상품 순서는 2번 조회 순서를 유지합니다. 기본은 1페이지 40개이며 요청당 최대 100개입니다.

API 기본값 `rank`는 상품이 등록된 진열 분류의 `MIN(display_rank)`를 사용하고, 값이 없으면 `99999`로 처리합니다. Shop 화면의 인기순은 `source_reviews`를 요청하며, 원본 자료의 리뷰수가 없으면 0으로 처리합니다. 가격순은 판매가, 할인율순은 정가와 판매가를 사용합니다. 최신순은 상품 ID 내림차순이며 같은 정렬 조건의 항목은 상품 ID 오름차순으로 정리합니다.

## 운영 API 확인 결과

같은 검색어에서 `include_categories`만 바꿔 응답의 `data.total`을 비교했습니다. 상품 카탈로그나 혜택 표시가 갱신되면 건수는 달라질 수 있습니다.

| 검색어 | 상품명·브랜드·분류·혜택 검색 | 상품명·브랜드 검색 |
| --- | ---: | ---: |
| 더모코스메틱 | 239 | 0 |
| 쿠폰 | 667 | 0 |
| 라운드랩 독도 | 12 | 12 |
| 클렌징 워터 | 54 | 20 |
| 클렌징 | 341 | 205 |

`클렌징` 검색 결과에서 상품명에 `화장솜`이 들어간 경우는 8건이었습니다. 여기에는 클렌징용 화장솜과 화장솜을 증정하는 클렌저 기획 상품이 함께 있었습니다.

## Locust 부하 테스트 시나리오

상품 검색 API를 대상으로 테스트 환경에서 실행하고, 화면이 실제 사용하는 정렬과 페이지 크기를 유지합니다. Locust에서는 요청 표시 이름을 유형별로 고정해 각각의 RPS, p95, p99, 실패율을 비교합니다.

| 유형 | 요청 예시 | 확인할 항목 |
| --- | --- | --- |
| 단일 상품 검색 | `q=라운드랩&include_categories=false` | 브랜드·상품명 부분 문자열 검색 |
| 분류·혜택 포함 | `q=더모코스메틱%20쿠폰&include_categories=true` | 단어별 조건과 카테고리 조회 비용 |
| 페이지·정렬 | `q=클렌징&page=2&sort=low` | 정렬과 페이지 이동에 따른 지연 |
| 결과 없음 | `q=locust-no-result-test` | HTTP 200, `items=[]`, `total=0` |

검색어 조건은 `LOWER(REPLACE(...))`와 앞에 `%`가 붙는 `LIKE`를 사용합니다. 브랜드와 카테고리에 일반 인덱스가 있어도, 이 부분 문자열 조건을 인덱스 범위 검색으로 처리할 수 있다고 가정하기 어렵습니다. 반면 정확한 브랜드 필터나 카테고리 연결 조회에 인덱스가 사용될 수 있습니다. 병목이 의심되면 테스트 DB에서 `COUNT(*)`, 상품 ID 정렬, 상품 정보 집계 쿼리의 실행 계획과 시간을 각각 확인합니다. [인덱스 정의](../backend/sql/modules/product_catalog.sql)

## 함께 쓰는 상품 제안

아래는 향후 기능 제안입니다. 기존 검색 결과 순서를 유지하고, 별도의 **함께 쓰는 상품** 영역에 추천을 표시하는 방식입니다.

| 검색어 | 함께 보여줄 상품 |
| --- | --- |
| 클렌징 워터, 립앤아이 리무버 | 화장솜 |
| 닦아 쓰는 토너 | 화장솜 |
| 쿠션 | 교체용 퍼프 |
| 메이크업 브러시 | 브러시 클렌저 |
| 네일 리무버 | 네일 제거용 패드 |
| 샴푸 | 트리트먼트 |

- `클렌징` 검색은 폼·오일·워터 등 여러 제품을 포함하므로, 화장솜은 추천 영역에 소수만 보여주거나 생략할 수 있습니다.
- `클렌징 워터` 검색에서는 추천 영역의 첫 번째에 화장솜을 보여줄 수 있습니다.

## 주문 검색

`GET /api/v1/user/auth/orders/search` (로그인 필요)

- `keyword`가 내부 숫자 주문 ID와 정확히 같거나, 띄어쓰기로 나눈 단어가 **모두** 아래 항목 중 한 곳에 포함되는 주문을 찾습니다(AND, 최대 10단어).
  - 화면에 표시하는 주문번호(`YYYYMMDDHHMMSS-000123`)
  - 주문 상품의 브랜드 + 상품명 (이어 붙여 비교, 대소문자·띄어쓰기 무시)
- 기간(`start`, `end`), 상태(`status`), 클레임(`claims`) 조건과 페이지네이션은 그대로입니다.
- 주문마다 `products`에 주문 상품의 최신 상품 정보(위 상품 정보와 같은 모양)를 담습니다. 상품 테이블에 없는 상품은 빠지고 `items`(상품 ID → 수량)에만 남습니다.

## 참고
- 구현은 [상품 검색 서비스](../backend/services/search/services/search_service.py), [상품 조회 쿼리](../backend/services/search/repositories/catalog_search_repository.py), [주문 검색 쿼리](../backend/services/order/repositories/checkout_repository.py)에 있습니다.
- 홈과 전체 상품·카테고리는 `GET /api/v1/user/products`에 `page`와 `page_size`를 지정합니다. 검색은 위 검색 API를 사용하고 장바구니·찜·최근 본 상품 등은 진입 시 기존 전체 카탈로그를 사용합니다.
- [상품 검색 테스트](../backend/services/search/tests/test_search.py)
