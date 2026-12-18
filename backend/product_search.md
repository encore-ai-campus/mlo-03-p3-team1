# 상품 부분 문자열 검색

고객몰 상단 검색은 GET /api/v1/user/products/search?q=립글로우 를 호출합니다.
검색어는 1~80자이며 소문자로 변환하고 공백을 제거합니다. %, _, !는 문자로 취급합니다.
상품명, 브랜드, 카테고리 및 키워드를 합친 search_text에 LIKE '%검색어%' 조건을 적용합니다.
결과는 중복을 제거한 상품 ID 최대 100개입니다. 현재 고객몰은 69개 상품을 표시합니다.
API 오류나 10초 초과 시 안내와 함께 기존 브라우저 검색으로 전환합니다. 매장 재고 검색은 기존 방식입니다.

## MariaDB 적용

DB 담당자 검토 후 신규 테이블이 없을 때만 sql/modules/product_search.sql을 한 번 실행합니다.
기존 테이블을 덮어쓰거나 자동으로 생성하지 않습니다. 최초 69행은 고객몰 catalog.js의 ID와 keywords에 대응합니다.
상품 순서, 이름이나 분류를 바꾸면 검색 데이터도 함께 갱신해야 합니다.

```sql
SELECT COUNT(*), COUNT(DISTINCT product_id) FROM product_search;
EXPLAIN SELECT DISTINCT product_id FROM product_search
WHERE search_text LIKE '%립글로우%' ESCAPE '!' ORDER BY product_id LIMIT 100;
```

선행 와일드카드로 전체 스캔이 발생할 수 있습니다. LIMIT은 결과 수만 제한합니다.
문제가 생기면 이전 앱 버전으로 복귀하고 테이블은 보존합니다.

## 로컬 검색 데이터 생성 및 실행

Node.js 24, Python 및 backend/requirements.txt의 패키지를 준비한 후 저장소 루트에서 실행합니다.

```sh
npm --prefix frontend ci
npm --prefix frontend run build:user
cd backend
python scripts/seed_products.py catalog.sqlite --rows 500000
python -m scripts.preview_search catalog.sqlite
```

http://127.0.0.1:49321 에서 검색할 수 있습니다. 검색 API만 제공하며 서비스 DB에 연결하지 않습니다.
기존 파일은 덮어쓰지 않습니다. 69개 상품에 서로 다른 SKU 문자열을 붙여 총 50만 행을 생성합니다.
생성기는 실행 계획과 검색 시간을 출력합니다. SQLite 측정 결과는 MariaDB와 다를 수 있습니다.
종료는 Ctrl+C이며 생성된 SQLite 파일은 버전 관리에서 제외합니다.
