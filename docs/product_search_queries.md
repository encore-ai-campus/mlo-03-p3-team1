# 쇼핑몰 상품 검색의 MariaDB 쿼리

쇼핑몰의 상품 검색과 매장 재고 화면의 상품 검색은 `GET /api/v1/user/search/products`를 사용한다. 기본 설정은 **상품명, 브랜드명, 대·소분류명, 혜택 표시**를 모두 검색한다. 상품 Q&A의 상품 선택은 `include_categories=false`를 보내 브랜드명과 상품명만 검색한다. [API 및 파라미터](product_search.md)

운영 부하 중 포착한 SQL 실행 계획과 단건 분석 결과는 [당시 측정 기록](https://github.com/encore-ai-campus/mlo-03-p3-team1/blob/b06506c/docs/rdb_search_load_test.md#운영-mariadb-병목-근거)에 있다.

## 1. 검색어가 SQL 조건으로 바뀌는 방식

- 입력을 공백 기준으로 나누고 소문자로 바꾼다. 앞에서부터 최대 10단어를 사용한다.
- 각 단어를 `%단어%` 패턴으로 만들어 SQLAlchemy에 바인딩한다. 사용자가 입력한 `%`, `_`, `!`는 일반 문자로 검색한다.
- 한 단어는 검색 대상 중 한 곳에서 일치하면 된다. 여러 단어가 들어오면 **모든 단어가** 일치해야 한다. 예를 들어 `더모코스메틱 쿠폰`은 첫 단어가 분류명, 두 번째 단어가 혜택 표시에서 각각 일치할 수 있다.
- 공백만 입력하면 빈 페이지를 반환하며 상품 검색 SQL은 실행하지 않는다.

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

카테고리 이름은 상품의 대표 분류(`products.category_id`)와 추가 진열 분류(`product_category_links`)에서 찾는다. 분류 이름 검색과 별도로, 화면에서 카테고리를 선택해 `category_id`를 보내면 그 분류 및 바로 아래 분류에 속한 상품으로 결과를 좁힌다. 브랜드 필터는 `brand_name`이 전달한 값과 같은 상품으로 제한한다. 이 필터들은 `include_categories=false`일 때도 사용할 수 있다.

## 2. 요청 한 번에 실행되는 조회

| 순서 | 조회 | 실제 동작 |
| --- | --- | --- |
| 1 | 검색 결과 전체 건수 | 검색어와 선택 필터를 적용한 `SELECT COUNT(*)` |
| 2 | 현재 페이지의 상품 ID | 같은 조건을 적용한 `SELECT p.product_id`에 정렬과 `LIMIT / OFFSET` 적용 |
| 3 | 현재 페이지의 상품 정보 | `WHERE product_id IN (...)`으로 가격·이미지·혜택을 불러오고, 온라인 재고 및 리뷰·찜 집계를 합침 |
| 4 | 현재 페이지의 진열 분류 | `product_category_links`에서 상품별 분류 ID와 진열 순서를 조회해 `links`에 추가 |

페이지에 상품이 있으면 **SQL 4개**, 검색 결과가 없거나 범위를 벗어난 페이지면 **SQL 2개**를 실행한다. 상세 정보를 합친 뒤 응답의 상품 순서는 2번 조회 순서를 유지한다. 기본은 1페이지 40개이며 요청당 최대 100개다.

기본 정렬 `rank`는 상품이 등록된 진열 분류의 `MIN(display_rank)`를 사용하고, 값이 없으면 `99999`로 처리한다. 가격순은 판매가, 할인율순은 정가와 판매가를 사용한다. 최신순은 상품 ID 내림차순이며 같은 정렬 조건의 항목은 상품 ID 오름차순으로 정리한다.

## 3. 운영 API 확인 결과

같은 검색어에서 `include_categories`만 바꿔 응답의 `data.total`을 비교했다. 상품 카탈로그나 혜택 표시가 갱신되면 건수는 달라질 수 있다.

| 검색어 | 상품명·브랜드·분류·혜택 검색 | 상품명·브랜드 검색 |
| --- | ---: | ---: |
| 더모코스메틱 | 239 | 0 |
| 쿠폰 | 667 | 0 |
| 라운드랩 독도 | 12 | 12 |
| 클렌징 워터 | 54 | 20 |
| 클렌징 | 341 | 205 |

`클렌징` 검색 결과에서 상품명에 `화장솜`이 들어간 경우는 8건이었다. 여기에는 클렌징용 화장솜과 화장솜을 증정하는 클렌저 기획 상품이 함께 있었다. 현재 검색 SQL은 검색어와 필드가 일치하는 상품을 반환한다.

## 4. Locust에서 비교할 검색 유형

상품 검색 API를 대상으로 실제 사용하는 정렬과 페이지 크기를 유지한다. Locust에서는 요청 표시 이름을 유형별로 고정해 각각의 RPS, p95, p99, 실패율을 비교한다.

| 유형 | 요청 예시 | 확인할 항목 |
| --- | --- | --- |
| 단일 상품 검색 | `q=라운드랩&include_categories=false` | 브랜드·상품명 부분 문자열 검색 |
| 분류·혜택 포함 | `q=더모코스메틱%20쿠폰&include_categories=true` | 단어별 조건과 카테고리 조회 비용 |
| 페이지·정렬 | `q=클렌징&page=2&sort=low` | 정렬과 페이지 이동에 따른 지연 |
| 결과 없음 | `q=locust-no-result-test` | HTTP 200, `items=[]`, `total=0` |

검색어 조건은 `LOWER(REPLACE(...))`와 앞에 `%`가 붙는 `LIKE`를 사용한다. 브랜드와 카테고리에 일반 인덱스가 있어도, 이 부분 문자열 조건을 인덱스 범위 검색으로 처리할 수 있다고 가정하기 어렵다. 반면 정확한 브랜드 필터나 카테고리 연결 조회에 인덱스가 사용될 수 있다. 병목이 의심되면 테스트 DB에서 `COUNT(*)`, 상품 ID 정렬, 상품 정보 집계 쿼리의 실행 계획과 시간을 각각 확인한다. [인덱스 정의](../backend/sql/modules/product_catalog.sql)

## 5. 함께 쓰는 상품 제안

검색 결과 아래에 **함께 쓰는 상품** 영역을 두고, 검색어의 용도에 맞는 상품을 소수 추천하는 안이다.

| 검색어 | 함께 보여줄 상품 |
| --- | --- |
| 클렌징 워터, 립앤아이 리무버 | 화장솜 |
| 닦아 쓰는 토너 | 화장솜 |
| 쿠션 | 교체용 퍼프 |
| 메이크업 브러시 | 브러시 클렌저 |
| 네일 리무버 | 네일 제거용 패드 |
| 샴푸 | 트리트먼트 |

`클렌징`처럼 범위가 넓은 검색어는 보조 추천으로 두고, `클렌징 워터`처럼 용도가 분명한 검색어에는 화장솜을 우선 추천할 수 있다.

## 구현 위치

- [검색 API](../backend/services/search/api/user.py#L15)
- [검색어 분리 및 패턴 처리](../backend/common/search.py)
- [검색 서비스](../backend/services/search/services/search_service.py#L39)
- [검색 조건 및 페이지 쿼리](../backend/services/search/repositories/catalog_search_repository.py#L29)
- [상품 정보 및 진열 분류 조회](../backend/common/product_queries.py#L30)
