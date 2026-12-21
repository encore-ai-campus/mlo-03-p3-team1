# 쇼핑몰 상품 검색

쇼핑몰 상품 검색은 MariaDB에서 직접 조회합니다. (#81 서버 검색 전환, #88 단어 분리·혜택 표시 검색 추가)

## API

`GET /api/v1/user/search/products`

| 파라미터 | 기본값 | 설명 |
| --- | --- | --- |
| `q` | (필수) | 검색어, 최대 150자 |
| `include_categories` | `true` | `true`면 분류명과 혜택 표시도 검색, `false`면 브랜드·상품명만 검색 |
| `sort` | `rank` | `rank`(진열 순위), `low`/`high`(판매가), `sale`(할인율), `new`(최신), `id` |
| `category_id` | 없음 | 대분류 또는 소분류 ID로 결과 제한 |
| `brand` | 없음 | 브랜드명이 정확히 같은 상품으로 결과 제한 |
| `page`, `page_size` | `1`, `40` | 페이지네이션 (`page_size` 최대 100) |

응답: `{"items": [상품 ID...], "total": 전체 건수, "page": 1, "page_size": 40}`

## 검색 규칙

- 검색어를 띄어쓰기로 나눈 단어가 **모두** 일치하는 상품을 찾습니다(AND). 앞에서부터 최대 10단어만 씁니다.
- 단어마다 아래 항목 중 어디서 일치해도 됩니다.

| 검색 항목 | 컬럼 | `include_categories=false` |
| --- | --- | --- |
| 브랜드 + 상품명 (이어 붙여 비교) | `products.brand_name`, `products.product_name` | 검색 |
| 진열 분류 (대분류 + 소분류, 이어 붙여 비교) | 대표 분류와 `product_category_links`의 추가 분류 | 제외 |
| 혜택 표시 (쿠폰·증정·오늘드림 등) | `products.flags` | 제외 |

- 대소문자와 띄어쓰기는 무시합니다. `%`, `_`, `!`는 일반 문자로 검색합니다.
- 예시
  - `크림 수분` → 상품명에 "수분"과 "크림"이 모두 있는 상품
  - `라운드랩 독도`, `라운드랩독도` → 브랜드 "라운드랩"의 "독도 ..." 상품
  - `더모코스메틱 쿠폰` → 더모 코스메틱 분류이면서 쿠폰 혜택이 있는 상품

## 화면별 사용

| 화면 | 파라미터 |
| --- | --- |
| 쇼핑몰 상품 검색 | `include_categories=true`, 선택한 정렬·분류·브랜드 |
| 매장 재고 찾기 상품 검색 | `sort=id`, 선택한 분류 |
| 상품 Q&A 상품 선택 | `include_categories=false`, `sort=id` |

## 참고

- `LIKE '%...%'` 검색이라 인덱스를 쓰지 않습니다. 상품 수가 크게 늘면 FULLTEXT 인덱스 도입을 검토합니다(DB 구조 변경이므로 승인 후 진행).
- 구현: `backend/app/services/user/search_service.py`, `backend/app/repositories/catalog_repository.py`
- 테스트: `backend/tests/user/test_products.py`
